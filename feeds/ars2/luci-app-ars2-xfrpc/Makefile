include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-ars2-xfrpc
PKG_VERSION:=1
PKG_RELEASE:=1

include $(INCLUDE_DIR)/package.mk

define Package/luci-app-ars2-xfrpc
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=ARS2 xfrpc LuCI interface
  DEPENDS:=+xfrpc +luci-base +!luci-app-xfrpc
  CONFLICTS:=luci-app-xfrpc
  PKGARCH:=all
endef

define Package/luci-app-ars2-xfrpc/description
  Legacy CBI interface for the ARS2 xfrpc service.
endef

define Build/Prepare
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/luci-app-ars2-xfrpc/install
	$(INSTALL_DIR) $(1)/usr/lib/lua/luci/controller/admin
	$(INSTALL_DATA) ./root/usr/lib/lua/luci/controller/admin/xfrpc.lua $(1)/usr/lib/lua/luci/controller/admin/xfrpc.lua
	$(INSTALL_DIR) $(1)/usr/lib/lua/luci/model/cbi
	$(INSTALL_DATA) ./root/usr/lib/lua/luci/model/cbi/xfrpc.lua $(1)/usr/lib/lua/luci/model/cbi/xfrpc.lua
endef

$(eval $(call BuildPackage,luci-app-ars2-xfrpc))
