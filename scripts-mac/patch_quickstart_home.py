#!/usr/bin/env python3
import re
import sys
from pathlib import Path


TEMPERATURE_SUMMARY_OLD = 'u("CPU温度","CPU temperature")+" "+(((f=b.system)==null?void 0:f.cpuTemperature)||0)+"℃"'
TEMPERATURE_SUMMARY_BAD = 'u("CPU温度","CPU temperature")+" "+(((f=b.system)==null?void 0:f.cpuTemperature)>0?f+"℃":u("未提供","Unavailable"))'
TEMPERATURE_SUMMARY_NEW = 'u("CPU温度","CPU temperature")+" "+(((f=b.system)==null?void 0:f.cpuTemperature)>0?f.cpuTemperature+"℃":u("未提供","Unavailable"))'


def replace_required(path, old, new):
    text = path.read_text(encoding="utf-8")
    alternatives = (old,) if isinstance(old, str) else old
    matches = [candidate for candidate in alternatives if text.count(candidate) == 1]
    if len(matches) == 1 and sum(text.count(candidate) for candidate in alternatives) == 1:
        path.write_text(text.replace(matches[0], new, 1), encoding="utf-8")
        return
    if not any(candidate in text for candidate in alternatives) and new in text:
        return
    raise SystemExit(f"unexpected QuickStart content in {path}")


def main():
    root = Path(sys.argv[1])
    app = root / "htdocs/luci-static/quickstart/app.js"
    index = root / "htdocs/luci-static/quickstart/index.js"
    backend = root / "luasrc/controller/istore_backend.lua"
    tests = root / "tests/security_regression.lua"
    template = root / "luasrc/view/quickstart/main.htm"

    replace_required(app, 'path:"/cgi-bin/luci/admin/system/ota"', 'path:"/cgi-bin/luci/admin/system/flash"')
    replace_required(app, 'Ar({url:l,method:"GET"})', 'fetch(l,{method:"GET",signal:AbortSignal.timeout(5000)}).then(async r=>{if(!r.ok)throw new Error("i18n HTTP "+r.status);return{data:await r.json()}})')
    replace_required(app, 'Ar({url:l,method:"GET",signal:AbortSignal.timeout(5000)})', 'fetch(l,{method:"GET",signal:AbortSignal.timeout(5000)}).then(async r=>{if(!r.ok)throw new Error("i18n HTTP "+r.status);return{data:await r.json()}})')
    replace_required(
        app,
        'const u=yield fetch(s,t);',
        'let u;try{u=yield fetch(s,ye({},t,{signal:AbortSignal.timeout(5000)}))}catch(m){if((t==null?void 0:t.method)&&t.method.toUpperCase()!=="GET")throw m;yield new Promise(v=>setTimeout(v,200));u=yield fetch(s,ye({},t,{signal:AbortSignal.timeout(5000)}))}',
    )
    replace_required(app, 'value:v.value/1.5,color:b.value', 'value:v.value>0?v.value/1.5:0,color:b.value')
    replace_required(app, 'label:c.value?`${v.value}℃`:"—"', 'label:c.value&&v.value>0?`${v.value}℃`:"—"')
    replace_required(app, 'b=R(()=>v.value<=115?"#22c55e":"#f97316")', 'b=R(()=>v.value<=0?"#6b7280":v.value<=115?"#22c55e":"#f97316")')
    replace_required(
        app,
        '{id:"temperature",label:n("CPU温度","CPU temp"),value:b,unit:"℃",percent:Math.max(0,Math.min(100,b/1.5)),color:b<=115?"#22c55e":"#f97316"}',
        '{id:"temperature",label:n("CPU温度","CPU temp"),value:b>0?b:"—",unit:b>0?"℃":"",percent:b>0?Math.max(0,Math.min(100,b/1.5)):0,color:b<=0?"#6b7280":b<=115?"#22c55e":"#f97316"}',
    )
    replace_required(app, (TEMPERATURE_SUMMARY_OLD, TEMPERATURE_SUMMARY_BAD), TEMPERATURE_SUMMARY_NEW)
    replace_required(
        app,
        'g3=s=>s==="manual"?["手动配置","Manual"]:s==="auto"?["自动获取","Automatic"]:["来源待确认","Source unknown"]',
        'g3=(s,t=[])=>s==="manual"?["手动配置","Manual"]:s==="auto"?["223.5.5.5","119.29.29.29","2400:3200::1","2402:4e00::"].some(n=>t.includes(n))?["公共 DNS + 自动获取","Public + automatic"]:["自动获取","Automatic"]:["来源待确认","Source unknown"]',
    )
    replace_required(
        app,
        'g=R(()=>{var ve;return r(g3((ve=n.data)==null?void 0:ve.dnsProto))})',
        'g=R(()=>{var ve,O;return r(g3((ve=n.data)==null?void 0:ve.dnsProto,((O=n.data)==null?void 0:O.dnsList)||[]))})',
    )
    replace_required(app, 's.app.tool==="firmware"&&!m.value?(i(),d("div",cv,[e("label",null,[e("input",{type:"checkbox",checked:w.value,disabled:S.value,onChange:A[0]||(A[0]=q=>P(q.target.checked))},null,40,dv),ue(a(p("自动检查更新","Automatically check for updates")),1)]),(U=o(v).checkUpdate)!=null&&U.needUpdate?(i(),d("span",uv,a(p("有可用更新","Update available")),1)):T("",!0),e("span",vv,a(C.value),1)])):T("",!0)', 'T("",!0)')

    replace_required(
        backend,
        '''  local sock = nixio.socket("unix", "stream")
  if not sock then
    http.status(500, "connect failed")
    return
  end
  if not sock:connect(ISTOREOS_SOCKET) then
    sock:close()
    http.status(500, "connect failed")
    return
  end''',
        '''  local sock
  for _ = 1, 100 do
    sock = nixio.socket("unix", "stream")
    if sock and sock:connect(ISTOREOS_SOCKET) then
      break
    end
    if sock then
      sock:close()
    end
    sock = nil
    nixio.nanosleep(0, 50000000)
  end
  if not sock then
    http.status(500, "connect failed")
    return
  end''',
    )

    replace_required(tests, 'local util = { shellquote = function(value) return "\'" .. value:gsub("\'", "\'\\\\\'\'") .. "\'" end }',
        'local util = { shellquote = function(value) return "\'" .. value:gsub("\'", "\'\\\\\'\'") .. "\'" end, contains = function(list, value) for _, item in ipairs(list) do if item == value then return true end end return false end }')
    replace_required(tests, 'proxy()\nassert(status == 500 and connects == 1 and closed == 1, "failed connection leaked socket")',
        'nixio.nanosleep = function() end\nproxy()\nassert(status == 500 and connects == 100 and closed == 100, "failed connection leaked socket or did not retry")')
    replace_required(tests, 'assert(status == 200 and sockets == 2 and connects == 2 and closed == 2,',
        'assert(status == 200 and sockets == 101 and connects == 101 and closed == 101,')
    replace_required(tests, 'assert(status == 500 and closed == 2, "socket creation failure not handled")',
        'assert(status == 500 and closed == 101, "socket creation failure not handled")')

    text = index.read_text(encoding="utf-8")
    if './app.js?v=ars2-6' not in text:
        for version in ('txJtMzYh', 'ars2-1', 'ars2-2', 'ars2-3', 'ars2-4', 'ars2-5'):
            old = f'from"./app.js?v={version}"'
            if old in text:
                index.write_text(text.replace(old, 'from"./app.js?v=ars2-6"', 1), encoding="utf-8")
                break
        else:
            raise SystemExit(f"unexpected QuickStart app import in {index}")

    text = template.read_text(encoding="utf-8")
    text, count = re.subn(
        r'local asset_version = "[^"]+"',
        'local asset_version = "0.18.0-ars2-6"',
        text,
        count=1,
    )
    if count != 1:
        raise SystemExit(f"unexpected QuickStart asset version in {template}")
    template.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
