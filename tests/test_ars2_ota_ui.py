import os
import sys
import unittest
from pathlib import Path


if os.environ.get("LUPA_PATH"):
    sys.path.insert(0, os.environ["LUPA_PATH"])
try:
    from lupa.lua51 import LuaRuntime
except ImportError:
    LuaRuntime = None


ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = (
    ROOT
    / "istoreos-tree/target/linux/armsr/base-files/usr/lib/lua/luci/controller/ars2_ota.lua"
)


class Ars2OtaUiTest(unittest.TestCase):
    def test_mutations_delegate_to_luci_post_security(self):
        source = CONTROLLER.read_text(encoding="utf-8")
        self.assertIn('require "luci.dispatcher"', source)
        self.assertIn("if not dispatcher.test_post_security() then", source)

    @unittest.skipUnless(LuaRuntime, "Lua 5.1 is required to execute the OTA controller")
    def test_csrf_invalid_input_and_confirmed_upgrade_behavior(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.execute(
            r'''
forms, method = {}, "GET"
executions, calls = {}, {}
response_status, allow_header, rendered = nil, nil, false
rendered_message = nil

local http = {
    formvalue = function(key) return forms[key] end,
    getenv = function(key) if key == "REQUEST_METHOD" then return method end end,
    status = function(code) response_status = code end,
    header = function(key, value) if key == "Allow" then allow_header = value end end,
    prepare_content = function() end,
}
local sys = {
    exec = function(command)
        executions[#executions + 1] = command
        return ""
    end,
    call = function(command)
        calls[#calls + 1] = command
        return 0
    end,
}
local dispatcher = {
    test_post_security = function()
        if method ~= "POST" then
            http.status(405, "Method Not Allowed")
            http.header("Allow", "POST")
            return false
        end
        if forms.token ~= "valid-token" then
            http.status(403, "Forbidden")
            return false
        end
        return true
    end,
}
package.preload["luci.http"] = function() return http end
package.preload["luci.dispatcher"] = function() return dispatcher end
package.preload["luci.jsonc"] = function() return {parse = function() return {} end} end
package.preload["luci.sys"] = function() return sys end
package.preload["luci.template"] = function() return {render = function(_, context)
    rendered = true
    rendered_message = context.message
end} end
package.preload["luci.util"] = function() return {
    shellquote = function(value) return "'" .. value:gsub("'", "'\\''") .. "'" end,
    trim = function(value) return value end,
} end
package.preload["luci.xml"] = function() return {pcdata = function(value) return value end} end

function request(request_method, values)
    forms, method = values, request_method
    executions, calls = {}, {}
    response_status, allow_header, rendered = nil, nil, false
    rendered_message = nil
    package.loaded["luci.controller.ars2_ota"].render_ota()
end

function assert_rejected(expected_status)
    assert(response_status == expected_status, "wrong rejection status")
    assert(#executions == 0 and #calls == 0, "rejected request reached a command")
    assert(not rendered, "rejected request rendered a success page")
end
'''
        )
        lua.eval("function(path) assert(loadfile(path))() end")(str(CONTROLLER))
        request = lua.globals().request
        assert_rejected = lua.globals().assert_rejected
        lua.globals().assert_rejected = assert_rejected

        def values(action, token=None, **extra):
            return {
                "action": action,
                "tag": None,
                "confirm": None,
                "proxy_url": None,
                "token": token,
                **extra,
            }

        request("GET", values("upgrade", tag="v1", confirm="yes"))
        assert_rejected(405)
        self.assertEqual(lua.eval("allow_header"), "POST")

        request("POST", values("upgrade", tag="v1", confirm="yes"))
        assert_rejected(403)

        request(
            "POST",
            values("save_proxy", token="valid-token", proxy_url="https://proxy.example/;reboot"),
        )
        self.assertEqual(lua.eval("#calls"), 0)
        self.assertEqual(lua.eval("#executions"), 2)
        self.assertIn("ars2-ota status", lua.eval("executions[1]"))
        self.assertTrue(lua.eval("rendered"))
        self.assertIn("加速地址", lua.globals().rendered_message)

        request("POST", values("upgrade", token="valid-token", tag="v1", confirm="no"))
        self.assertEqual(lua.eval("#executions"), 2)
        self.assertIn("ars2-ota status", lua.eval("executions[1]"))
        self.assertIn("确认", lua.globals().rendered_message)

        request("POST", values("upgrade", token="valid-token", tag="v1", confirm="yes"))
        self.assertEqual(lua.eval("#executions"), 3)
        self.assertIn("ars2-ota upgrade 'v1'", lua.eval("executions[1]"))
        self.assertIn("ars2-ota status", lua.eval("executions[2]"))

        request("GET", values("status"))
        self.assertEqual(lua.eval("#executions"), 2)
        self.assertIn("ars2-ota status", lua.eval("executions[1]"))
        self.assertTrue(lua.eval("rendered"))


if __name__ == "__main__":
    unittest.main()
