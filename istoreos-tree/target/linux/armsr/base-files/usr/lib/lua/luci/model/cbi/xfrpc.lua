local sys = require "luci.sys"
local m = Map("xfrpc", "xfrpc", "xfrpc is a C language frp client for frps.")
local common = m:section(NamedSection, "common", "xfrpc", "Common Settings")
local status = common:option(DummyValue, "_status", "Service status")
status.value = function()
	return sys.call("pidof xfrpc >/dev/null") == 0 and "RUNNING" or "NOT RUNNING"
end
local enabled = common:option(Flag, "enabled", "Enable xfrpc service")
enabled.default = 0
enabled.rmempty = false
common:option(Value, "server_addr", "Server address").datatype = "host"
common:option(Value, "server_port", "Server port").datatype = "port"
common:option(Value, "token", "Token")
local loglevel = common:option(ListValue, "loglevel", "Log level")
for _, level in ipairs({8, 7, 6, 5, 4, 3, 2, 1}) do
	loglevel:value(level, tostring(level))
end
local proxies = m:section(TypedSection, "xfrpc", "Proxy Settings")
proxies.addremove = true
proxies.filter = function(self, section)
	return section ~= "common"
end
proxies:option(Value, "local_ip", "Local IP")
proxies:option(Value, "local_port", "Local port").datatype = "port"
local proxy_type = proxies:option(ListValue, "type", "Proxy type")
proxy_type:value("tcp")
proxy_type:value("udp")
proxy_type:value("http")
proxy_type:value("https")
proxies:option(Value, "remote_port", "Remote port").datatype = "port"
proxies:option(Value, "custom_domains", "Custom domains")
proxies:option(Value, "subdomain", "Subdomain")
return m
