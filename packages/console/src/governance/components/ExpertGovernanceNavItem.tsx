import { Building2 } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

import { SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import { useTranslation } from "@/i18n/useI18n";

import { isGovernanceAdmin, useMe } from "../session/AdminSession";

/**
 * Sidebar entry, composed into the native `AppSidebar` at build time. It
 * renders nothing unless the server says this identity manages experts —
 * and hiding it is cosmetic: the route itself is gated, so navigating
 * straight to `/experts` without the right is still refused.
 */
export function ExpertGovernanceNavItem() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { data: me } = useMe();

  if (!me || !isGovernanceAdmin(me)) return null;

  const active =
    location.pathname === "/experts" || location.pathname.startsWith("/experts/");

  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        tooltip={{ children: t("governance.nav"), hidden: false }}
        isActive={active}
        onClick={() => navigate("/experts")}
        className="justify-center"
      >
        <Building2 />
      </SidebarMenuButton>
    </SidebarMenuItem>
  );
}
