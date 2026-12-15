module("luci.controller.admin.xfrpc", package.seeall)

function index()
	entry({"admin", "services", "xfrpc"}, cbi("xfrpc"), _("xfrpc"), 90)
end
