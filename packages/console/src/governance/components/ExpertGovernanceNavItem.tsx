import { Building2, Users } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

import { SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import { useTranslation } from "@/i18n/useI18n";

import { isApproverOnly, isGovernanceAdmin, useMe } from "../session/AdminSession";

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

  if (!me || (!isGovernanceAdmin(me) && !isApproverOnly(me))) return null;

  const approverOnly = isApproverOnly(me);
  const active = approverOnly
    ? location.pathname === "/approvals"
    : location.pathname === "/experts" || location.pathname.startsWith("/experts/");

  const showMembers = (me.roles ?? []).includes("platform_admin") ||
    (me.platform_roles ?? []).includes("platform_admin");

  return (
    <>
      <SidebarMenuItem>
        <SidebarMenuButton
          tooltip={{
            children: t(approverOnly ? "governance.subscriptions.inbox" : "governance.nav"),
            hidden: false,
          }}
          isActive={active}
          onClick={() => navigate(approverOnly ? "/approvals" : "/experts")}
          className="justify-center"
        >
          <Building2 />
        </SidebarMenuButton>
      </SidebarMenuItem>
      {showMembers && (
        <SidebarMenuItem>
          <SidebarMenuButton
            tooltip={{ children: t("governance.members.nav"), hidden: false }}
            isActive={location.pathname.startsWith("/governance/members")}
            onClick={() => navigate("/governance/members")}
            className="justify-center"
          >
            <Users />
          </SidebarMenuButton>
        </SidebarMenuItem>
      )}
    </>
  );
}
