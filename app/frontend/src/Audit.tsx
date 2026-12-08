import { api } from "./api";
import type { AuditResponse } from "./types";
import { Card, Chip, useLoad } from "./ui";

export function Audit({ ws, version }: { ws: number; version: number }) {
  const { data, error } = useLoad(() => api.get<AuditResponse>(`/workspaces/${ws}/audit/`), [ws, version]);
  if (error) return <Card><div role="alert">{error}</div></Card>;
  if (!data) return <Card>Loading the audit trail…</Card>;
  const v = data.verify;
  return (
    <>
      <div className={"note" + (v.intact ? "" : " bad")} role="status">
        {v.intact ? <><Chip t="ok">Intact</Chip> The chain is intact across {v.entries} entries.</> : <><Chip t="bad">Broken</Chip> The chain breaks at entry {v.first_bad_seq}. Someone has changed or removed an earlier entry.</>}
      </div>
      <div className="tablewrap">
        <table>
          <thead><tr><th>When</th><th>Who</th><th>What</th><th>Code</th></tr></thead>
          <tbody>{data.entries.map((e) => <tr key={e.seq}><td className="num">{e.ts}</td><td>{e.actor}</td><td>{e.action}</td><td className="num">{e.hash}</td></tr>)}</tbody>
        </table>
      </div>
    </>
  );
}
