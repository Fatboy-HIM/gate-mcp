import { api } from "./api";
import type { AuditResponse } from "./types";
import { Callout, Empty, Loading, LoadError, formatDateTime, plural, useLoad } from "./ui";

export function Audit({ ws, version }: { ws: number; version: number }) {
  const { data, error, reload } = useLoad(() => api.get<AuditResponse>(`/workspaces/${ws}/audit/`), [ws, version]);
  if (error) return <LoadError what="The audit trail" error={error} onRetry={reload} />;
  if (!data) return <Loading label="Loading the audit trail" rows={5} />;
  const v = data.verify;
  return (
    <>
      <p className="lede">
        Every change to the books is written to this trail with who made it and when. Each entry carries a code worked out from the entry before it,
        so an edited entry, or one missing from the middle, breaks the chain and shows up here. The chain cannot show that the most recent entries were removed.
      </p>
      {v.intact ? (
        <Callout tone="info" title="Chain intact" role="status">
          <p>All {plural(v.entries, "entry", "entries")} link correctly. None has been edited, and none is missing from the middle.</p>
        </Callout>
      ) : (
        <Callout tone="danger" title="Chain broken" role="status">
          <p>The chain breaks at entry {v.first_bad_seq}. An earlier entry was edited or removed. Do not rely on this trail until your administrator has looked into it.</p>
        </Callout>
      )}
      {data.entries.length === 0 ? (
        <Empty title="No entries yet">Entries appear here as soon as someone changes the books.</Empty>
      ) : (
        <div className="tablewrap">
          <table>
            <thead><tr><th>When (Lagos time)</th><th>Who</th><th>What happened</th><th>Entry code</th></tr></thead>
            <tbody>
              {data.entries.map((e) => (
                <tr key={e.seq}>
                  <td className="num" style={{ whiteSpace: "nowrap" }}>{formatDateTime(e.ts)}</td>
                  <td>{e.actor}</td>
                  <td>{e.action}</td>
                  <td className="num label">{e.hash}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
