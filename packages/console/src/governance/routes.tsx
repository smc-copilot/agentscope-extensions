import { WorkbenchPage } from "./workbench/WorkbenchPage";
import type { ReactNode } from "react";
import type { RouteObject } from "react-router-dom";

import { ExpertAuthorizationsPage } from "./pages/ExpertAuthorizationsPage";
import { ExpertDetailPage } from "./pages/ExpertDetailPage";
import { ExpertGovernancePage } from "./pages/ExpertGovernancePage";
import { ExpertResourcesPage } from "./pages/ExpertResourcesPage";
import { ExpertSubscriptionsPage } from "./pages/ExpertSubscriptionsPage";
import { ApprovalsInboxPage } from "./pages/ApprovalsInboxPage";
import { MembersPage } from "./pages/MembersPage";
import { TaxonomyPage } from "./pages/TaxonomyPage";
import { RequireApprover, RequireGovernance } from "./session/AdminSession";

/**
 * Inserted into the native router's content children, so the governance
 * pages share one app root, one router and one layout with the native
 * ones. `RequireGovernance` is a pathless parent: every child is gated by
 * the same `me` read, and `/experts/:expertId` cannot be reached by typing
 * the URL without it.
 */
export const governanceRouteChildren: RouteObject[] = [
  {
    element: <RequireGovernance />,
    children: [
      { path: "/experts", element: <ExpertGovernancePage /> },
      { path: "/governance/members", element: <MembersPage /> },
      // Static before parameterised: `taxonomy` is a page, not an expert id.
      { path: "/experts/taxonomy", element: <TaxonomyPage /> },
      { path: "/experts/new", element: <WorkbenchPage mode="new" /> },
      { path: "/experts/adopt", element: <WorkbenchPage mode="adopt" /> },
      { path: "/experts/:expertId/workbench", element: <WorkbenchPage mode="edit" /> },
      { path: "/experts/:expertId", element: <ExpertDetailPage /> },
      { path: "/experts/:expertId/resources", element: <ExpertResourcesPage /> },
      {
        path: "/experts/:expertId/authorizations",
        element: <ExpertAuthorizationsPage />,
      },
      {
        path: "/experts/:expertId/subscriptions",
        element: <ExpertSubscriptionsPage />,
      },
    ],
  },
  {
    path: "/approvals",
    element: (
      <RequireApprover>
        <ApprovalsInboxPage />
      </RequireApprover>
    ),
  },
];

/**
 * The native host already provides `QueryClientProvider`, the router and
 * the toaster, and a second instance of any of them would split the cache
 * or the history. Nothing extra is wrapped here — the hook stays so the
 * composition patch has one stable place to grow into.
 */
export function GovernanceProviders({ children }: { children: ReactNode }) {
  return <>{children}</>;
}
