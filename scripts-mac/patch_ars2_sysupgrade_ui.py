#!/usr/bin/env python3
import sys
from pathlib import Path


declaration = """const callSystemValidateFirmwareImage = rpc.declare({
\tobject: 'system',
\tmethod: 'validate_firmware_image',
\tparams: [ 'path' ],
\texpect: { '': { valid: false, forcable: true } }
});

"""
validation = """\t\t\t\treturn callSystemValidateFirmwareImage('/tmp/firmware.bin')
\t\t\t\t\t.then(function(res) { return [ reply, res ]; });
"""
validated = """\t\t\t\treturn [ reply, { valid: false, forceable: true, allow_backup: true } ];
"""
test = """\t\t\t\treturn fs.exec('/sbin/sysupgrade', [ '--test', '/tmp/firmware.bin' ])
\t\t\t\t\t.then(function(res) { reply.push(res); return reply; });
"""
tested = """\t\t\t\treturn fs.exec('/sbin/sysupgrade', [ '--test', '/tmp/firmware.bin' ])
\t\t\t\t\t.then(function(res) {
\t\t\t\t\t\treply[1].valid = (res.code == 0);
\t\t\t\t\t\treply.push(res);
\t\t\t\t\t\treturn reply;
\t\t\t\t\t});
"""
timeout = "const isReadonlyView = !L.hasViewPermission();\n"
timeout_patched = timeout + "\nL.env.rpctimeout = 120;\n"


def replace_required(source, text, alternatives, new):
    candidates = (alternatives,) if isinstance(alternatives, str) else alternatives
    matches = [candidate for candidate in candidates if text.count(candidate) == 1]
    if len(matches) != 1 or sum(text.count(candidate) for candidate in candidates) != 1:
        raise SystemExit(f"unexpected sysupgrade UI content in {source}")
    return text.replace(matches[0], new, 1)


def main():
    source = Path(sys.argv[1])
    menu = Path(sys.argv[2])
    text = source.read_text()
    for old, new in [
        ((declaration, declaration.replace("const ", "var ", 1)), ""),
        (validation, validated),
        (test, tested),
        ((timeout, timeout.replace("const ", "var ", 1)), timeout_patched),
        (
            "\t\t\t\tui.showModal(_('Flash image?'), body);\n\t\t\t}, this, ev.target))\n\t\t\t.catch(function(e) { ui.addNotification(null, E('p', e.message)) })",
            "\t\t\t\tui.showModal(_('Flash image?'), body);\n\t\t\t}, this, ev.target))\n\t\t\t.catch(function(e) { ui.hideModal(); ui.addNotification(null, E('p', e.message)) })",
        ),
    ]:
        text = replace_required(source, text, old, new)
    if text.count("'192.168.1.1'") != 3:
        raise SystemExit(f"unexpected fallback network addresses in {source}")
    text = text.replace("'192.168.1.1'", "'192.168.100.1'")
    source.with_name("flash_ars2.js").write_text(text)

    menu_text = menu.read_text()
    old_path = '"path": "system/flash"'
    new_path = '"path": "system/flash_ars2"'
    if old_path in menu_text:
        if menu_text.count(old_path) != 1:
            raise SystemExit(f"unexpected flash menu content in {menu}")
        menu.write_text(menu_text.replace(old_path, new_path, 1))
    elif new_path not in menu_text:
        raise SystemExit(f"flash menu patch did not apply to {menu}")


if __name__ == "__main__":
    main()
