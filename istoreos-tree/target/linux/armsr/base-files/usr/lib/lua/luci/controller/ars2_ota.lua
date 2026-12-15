module("luci.controller.ars2_ota", package.seeall)

local http = require "luci.http"
local dispatcher = require "luci.dispatcher"
local jsonc = require "luci.jsonc"
local sys = require "luci.sys"
local template = require "luci.template"
local util = require "luci.util"
local xml = require "luci.xml"

function index()
	entry({"admin", "system", "ars2_ota"}, call("render_ota"), _("ARS2 OTA"), 60)
end

local function run(arguments)
	return sys.exec("/usr/sbin/ars2-ota " .. arguments .. " 2>&1")
end

local function valid_proxy_url(value)
	if value == "" then
		return true
	end
	return #value <= 240 and not value:find("%s") and value:match("^https?://[%w%-%._~:/]+$") ~= nil
end

local function releases_from_json(raw)
	local result = {}
	local data = jsonc.parse(raw)
	if type(data) ~= "table" then
		return result
	end
	for _, release in ipairs(data) do
		if type(release) == "table" and release.draft ~= true and release.prerelease ~= true and type(release.tag_name) == "string" then
			local assets = {}
			for _, asset in ipairs(release.assets or {}) do
				assets[asset.name] = asset.size
			end
			if assets["ars2-sysupgrade.img"] and assets.SHA256SUMS and assets["manifest.json"] then
				result[#result + 1] = {
					tag = release.tag_name,
					published = release.published_at or "",
					size = assets["ars2-sysupgrade.img"],
				}
			end
		end
	end
	return result
end

function render_ota()
	local action = http.formvalue("action") or "status"
	local tag = http.formvalue("tag") or ""
	local confirm = http.formvalue("confirm") == "yes"
	local message = ""
	local releases = {}

	if action ~= "status" then
		if not dispatcher.test_post_security() then
			return
		end
	end

	if action == "save_proxy" then
		local proxy_url = http.formvalue("proxy_url") or ""
		if not valid_proxy_url(proxy_url) then
			message = "加速地址必须为空或以 http:// 或 https:// 开头，且不能包含空格。"
		else
			local rc = sys.call("/sbin/uci set ars2_ota.config.proxy_url=" .. util.shellquote(proxy_url) .. " && /sbin/uci commit ars2_ota")
			message = rc == 0 and "下载加速地址已保存。" or "保存加速地址失败。"
		end
	elseif action == "check" then
		releases = releases_from_json(run("list"))
		if #releases == 0 then
			message = "没有找到包含完整 ARS2 资产的 stable Release；请检查网络、权限或稍后再试。"
		end
	elseif action == "download" then
		if not confirm then
			message = "请先确认需要下载并校验的版本。"
		elseif tag ~= "" then
			message = run("download " .. util.shellquote(tag))
		end
	elseif action == "upgrade" then
		if not confirm then
			message = "请再次确认写入固件并重启。"
		elseif tag ~= "" then
			message = run("upgrade " .. util.shellquote(tag))
		end
	end

	local status = run("status")
	local verified = {}
	for line in status:gmatch("[^\r\n]+") do
		local name, hash = line:match("^(%S+)%s+(%x+)$")
		if name and hash then
			verified[#verified + 1] = { tag = name, hash = hash }
		end
	end

	http.prepare_content("text/html")
	template.render("ars2_ota", {
		message = xml.pcdata(message),
		releases = releases,
		verified = verified,
		status = xml.pcdata(status),
		proxy_url = util.trim(sys.exec("/sbin/uci -q get ars2_ota.config.proxy_url 2>/dev/null")),
		pcdata = xml.pcdata,
	})
end
