import { Building2, CheckCircle2, Globe2, GraduationCap, ShieldAlert, ShieldCheck } from "lucide-react";
import type { StateRuleBook } from "@/lib/queries";
import { Badge, Card, CardHeader } from "@/components/ui/core";

export function StateRuleBookCard({ book, compact }: { book: StateRuleBook; compact?: boolean }) {
  const p = book.rules_payload ?? {};
  const rounds = p.round_rules ?? {};
  const nri = p.nri_rules ?? {};
  const portal = p.official_portal;

  return (
    <Card className="overflow-hidden border-royal-200/80 shadow-sm">
      <CardHeader
        title={`${book.state_name} (${book.state_code}) — 1-Page Counselling Rule Book`}
        subtitle={`${book.exam_code.replace("_", " ")} · ${book.course_code} · Cycle ${book.effective_year}${book.authority_code ? ` · Authority: ${book.authority_code}` : ""}`}
        icon={<ShieldCheck className="h-4 w-4 text-royal-600" />}
        action={
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={book.state_policy === "open_state" ? "green" : "amber"}>
              {book.state_policy.replace(/_/g, " ")}
            </Badge>
            <Badge tone="royal">{book.aiq_percent}% AIQ / {book.state_quota_percent}% SQ</Badge>
            <Badge tone={book.verification_status === "verified" ? "green" : "amber"}>{book.verification_status === "verified" ? "Verified" : "Not yet verified"}</Badge>
          </div>
        }
      />
      <div className="space-y-5 p-5">
        {book.verification_status !== "verified" && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            Draft summary, not yet checked against {book.state_name}'s official information bulletin. Rules change every year: confirm on the counselling authority's website before you apply.
          </p>
        )}
        <p className="text-sm leading-relaxed text-ink-700">{book.summary}</p>

        {/* 4 College Categories */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-ink-100 bg-ink-50/60 p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-royal-700">
              <Globe2 className="h-3.5 w-3.5" /> 1. Central / AIIMS
            </div>
            <p className="mt-1.5 text-xs text-ink-600 leading-relaxed">
              {p.central_and_aiims?.note ?? "Counselling by MCC; zero state domicile restriction."}
            </p>
          </div>
          <div className="rounded-xl border border-ink-100 bg-ink-50/60 p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-indigo-700">
              <GraduationCap className="h-3.5 w-3.5" /> 2. Deemed (MCC)
            </div>
            <p className="mt-1.5 text-xs text-ink-600 leading-relaxed">
              {p.deemed_universities?.note ?? "Private deemed universities governed by MCC central rules."}
            </p>
          </div>
          <div className="rounded-xl border border-ink-100 bg-emerald-50/40 p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-emerald-700">
              <Building2 className="h-3.5 w-3.5" /> 3. State Government
            </div>
            <p className="mt-1.5 text-xs text-ink-600 leading-relaxed">
              {p.state_government?.note ?? `${book.aiq_percent}% AIQ open nationwide (MCC); ${book.state_quota_percent}% State Quota for domicile only.`}
            </p>
          </div>
          <div className="rounded-xl border border-ink-100 bg-amber-50/40 p-3.5">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-amber-800">
              <ShieldAlert className="h-3.5 w-3.5" /> 4. State Private
            </div>
            <p className="mt-1.5 text-xs text-ink-600 leading-relaxed">
              {p.state_private?.note ?? "No 15% AIQ in private colleges. Governed by state domicile & NRI rules."}
            </p>
          </div>
        </div>

        {!compact && (
          <div className="grid gap-4 lg:grid-cols-2">
            {/* Round-wise rules */}
            {Object.keys(rounds).length > 0 && (
              <div className="rounded-xl border border-ink-100 p-4">
                <h4 className="text-xs font-bold uppercase tracking-wider text-ink-500">Round-by-Round Access Rules</h4>
                <ul className="mt-2.5 space-y-2 text-xs text-ink-700">
                  {Object.entries(rounds).map(([rnd, txt]) => (
                    <li key={rnd} className="flex gap-2">
                      <span className="shrink-0 rounded bg-royal-50 px-1.5 py-0.5 font-mono font-bold text-royal-700">{rnd}</span>
                      <span>{txt}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* NRI + Key Highlights */}
            <div className="space-y-3 rounded-xl border border-ink-100 p-4">
              {nri.eligibility && (
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-ink-500">
                    NRI Quota ({nri.quota_percent ?? book.nri_quota_percent}%)
                  </h4>
                  <p className="mt-1 text-xs text-ink-700">{nri.eligibility}</p>
                  {nri.fee_note && <p className="mt-1 text-xs text-amber-800">{nri.fee_note}</p>}
                </div>
              )}
              {!!p.key_notes?.length && (
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-ink-500">Key Takeaways</h4>
                  <ul className="mt-1.5 space-y-1 text-xs text-ink-600">
                    {p.key_notes.map((n, i) => (
                      <li key={i} className="flex items-start gap-1.5">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                        <span>{n}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        )}

        {portal && (
          <p className="text-xs text-ink-500">
            Official counselling portal:{" "}
            <a className="link font-medium" href={portal} target="_blank" rel="noopener nofollow">
              {portal}
            </a>
          </p>
        )}
      </div>
    </Card>
  );
}
