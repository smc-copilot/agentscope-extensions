import type { AgentView } from "@/api";
import { AgentSelect } from "@/components/select/AgentSelect";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAgents } from "@/hooks/useAgents";
import { useTranslation } from "@/i18n/useI18n";

import type { GovernanceItem, OverviewResponse } from "../api/types";
import { bindableAgentIds } from "../lib/capabilities";

export interface Candidate {
  agentId: string;
  name: string;
  source?: string | null;
  editable?: boolean | null;
}

interface Props {
  overview: OverviewResponse;
  value: string | null;
  disabled?: boolean;
  onChange: (agentId: string) => void;
}

/**
 * Candidates always come from the server's answer. There is no free-text
 * agent id anywhere: an id the overview did not mark bindable is not
 * offered, so the operator cannot type their way past the check.
 *
 * `useAgents` reads the whole native list on mount, so the branch that
 * uses it is a separate component — rendering it unconditionally would
 * hand the full list to viewers the server already told us are restricted.
 */
export function AgentCandidatePicker({ overview, value, disabled, onChange }: Props) {
  const bindable = bindableAgentIds(overview);
  const fullNativeRead = overview.native.state === "ok" && overview.native.complete;

  if (fullNativeRead) {
    return (
      <NativeAgentPicker
        bindable={bindable}
        value={value}
        disabled={disabled}
        onChange={onChange}
      />
    );
  }
  return (
    <SummaryAgentPicker
      candidates={summaryCandidates(overview.items, bindable)}
      value={value}
      disabled={disabled}
      onChange={onChange}
    />
  );
}

function summaryCandidates(items: GovernanceItem[], bindable: Set<string>): Candidate[] {
  return items
    .filter((item) => item.native?.agent_id && bindable.has(item.native.agent_id))
    .map((item) => ({
      agentId: item.native!.agent_id,
      name: item.native!.name ?? item.native!.agent_id,
      source: item.native!.source,
      editable: item.native!.editable,
    }));
}

interface NativePickerProps {
  bindable: Set<string>;
  value: string | null;
  disabled?: boolean;
  onChange: (agentId: string) => void;
}

/**
 * The native list and the server's bindable set are intersected, never
 * concatenated — a locally visible agent the server did not clear stays
 * out of the picker.
 */
function NativeAgentPicker({ bindable, value, disabled, onChange }: NativePickerProps) {
  const { t } = useTranslation();
  const { agents, loading, error } = useAgents();

  if (error) {
    return (
      <SummaryAgentPicker
        candidates={[]}
        value={value}
        disabled={disabled}
        onChange={onChange}
        emptyKey="governance.bind.nativeListFailed"
      />
    );
  }

  const eligible: AgentView[] = agents.filter((agent) => bindable.has(agent.id));

  return (
    <AgentSelect
      agents={eligible}
      value={value}
      onChange={onChange}
      disabled={disabled || loading}
      placeholder={
        loading ? t("governance.bind.loadingCandidates") : t("governance.bind.selectAgent")
      }
      className="w-full"
    />
  );
}

interface SummaryPickerProps {
  candidates: Candidate[];
  value: string | null;
  disabled?: boolean;
  onChange: (agentId: string) => void;
  emptyKey?: string;
}

function SummaryAgentPicker({
  candidates,
  value,
  disabled,
  onChange,
  emptyKey = "governance.bind.noCandidates",
}: SummaryPickerProps) {
  const { t } = useTranslation();

  if (candidates.length === 0) {
    return <p className="text-muted-foreground text-sm">{t(emptyKey)}</p>;
  }

  return (
    <Select value={value ?? undefined} disabled={disabled} onValueChange={onChange}>
      <SelectTrigger className="w-full">
        <SelectValue placeholder={t("governance.bind.selectAgent")} />
      </SelectTrigger>
      <SelectContent>
        {candidates.map((candidate) => (
          <SelectItem key={candidate.agentId} value={candidate.agentId}>
            <span className="truncate">{candidate.name}</span>
            {candidate.source && (
              <span className="text-muted-foreground ml-2 text-xs">{candidate.source}</span>
            )}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
