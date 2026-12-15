"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  BadgeCheck,
  Check,
  Loader2,
  LogOut,
  PiggyBank,
  Shield,
  Trash2,
  User,
} from "lucide-react";
import BrandMark from "@/components/BrandMark";
import { useAuth } from "@/context/AuthContext";
import {
  createSavingsPlan,
  deleteSavingsPlan,
  fmtBDT,
  fmtCurrency,
  listSavingsPlans,
  openDpsAccount,
  openSavedPlan,
  payDpsInstallment,
  recommendSavings,
} from "@/lib/api";
import { STRINGS, applyDocLang, savedLang, type Lang } from "@/lib/i18n";
import type { SavingsPlanRecord, SavingsRecommendation } from "@/lib/types";

function LangToggle({
  lang,
  onLang,
}: {
  lang: Lang;
  onLang: (l: Lang) => void;
}) {
  return (
    <div className="flex rounded-lg border border-[#DCE3EC] bg-[#F4F7FB] p-1 text-xs font-semibold">
      <button
        type="button"
        onClick={() => onLang("en")}
        className={`rounded-md px-2.5 py-1 ${
          lang === "en"
            ? "bg-white border border-[#DCE3EC] text-[#0C2340] shadow-sm"
            : "text-[#64748B] hover:text-[#0C2340]"
        }`}
      >
        EN
      </button>
      <button
        type="button"
        onClick={() => onLang("bn")}
        className={`rounded-md px-2.5 py-1 ${
          lang === "bn"
            ? "bg-white border border-[#DCE3EC] text-[#0C2340] shadow-sm"
            : "text-[#64748B] hover:text-[#0C2340]"
        }`}
      >
        বাং
      </button>
    </div>
  );
}

function SavingsTopBar({
  lang,
  onLang,
}: {
  lang: Lang;
  onLang: (l: Lang) => void;
}) {
  const t = STRINGS[lang];
  const { isAuthenticated, role, email, logout } = useAuth();
  const router = useRouter();
  const handleLogout = () => {
    logout();
    router.push("/login");
  };
  return (
    <header
      className="sticky top-0 z-30 border-b border-[#DCE3EC] bg-white"
      style={{ height: 64 }}
    >
      <div className="xpay-container flex h-full items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <a href="/" className="flex items-center">
            <BrandMark />
          </a>
          <nav className="hidden sm:flex items-center gap-6 text-sm">
            <a
              href="/"
              className="pb-1 font-medium border-b-2 border-transparent text-[#64748B] hover:text-[#0C2340]"
            >
              {t.navSend}
            </a>
            <a
              href="/roi"
              className="pb-1 font-medium border-b-2 border-transparent text-[#64748B] hover:text-[#0C2340]"
            >
              {t.navRoi}
            </a>
            <a
              href="/savings"
              className="pb-1 font-medium border-b-2 border-[var(--xpay-primary)] text-[#0C2340]"
            >
              {t.navSavings}
            </a>
            {isAuthenticated && role === "admin" && (
              <a
                href="/admin"
                className="pb-1 font-medium border-b-2 border-transparent text-[#64748B] hover:text-[#0C2340]"
              >
                Admin Panel
              </a>
            )}
          </nav>
        </div>
        <div className="flex items-center gap-3">
          <LangToggle lang={lang} onLang={onLang} />
          {isAuthenticated ? (
            <div className="hidden sm:flex items-center gap-2">
              <span className="hidden lg:inline-flex items-center gap-1.5 rounded-full border border-[#DCE3EC] bg-[#F4F7FB] px-2.5 py-1 text-xs font-medium text-[#0C2340]">
                <User size={12} /> {email} · {role}
              </span>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE3EC] bg-white px-3 py-1.5 text-xs font-semibold text-[#0C2340] hover:bg-[#F4F7FB]"
              >
                <LogOut size={14} /> Logout
              </button>
            </div>
          ) : (
            <a
              href="/login"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-[var(--xpay-primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--xpay-primary-hover)]"
            >
              Login
            </a>
          )}
        </div>
      </div>
    </header>
  );
}

export default function SavingsPage() {
  const { isAuthenticated, role, email, loading: authLoading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!authLoading && !isAuthenticated) router.push("/login");
  }, [authLoading, isAuthenticated, router]);

  const [lang, setLang] = useState<Lang>("en");
  const [monthlyRemit, setMonthlyRemit] = useState<number>(1000);
  const [savingsRatio, setSavingsRatio] = useState<number>(0.15);
  const [customDps, setCustomDps] = useState<string>("");
  const [tenureMonths, setTenureMonths] = useState<number>(24);
  const [selectedTierId, setSelectedTierId] = useState<string>("bank_formal_dps");

  // Open DPS form state
  const [holderName, setHolderName] = useState<string>("Rahim Uddin");
  const [nomineeName, setNomineeName] = useState<string>("Fatema Begum");
  const [nomineeRelation, setNomineeRelation] = useState<string>("Mother");
  const [payoutAccount, setPayoutAccount] = useState<string>("bKash 01711-000000");
  const [autoFund, setAutoFund] = useState<boolean>(true);

  const [rec, setRec] = useState<SavingsRecommendation | null>(null);
  const [plans, setPlans] = useState<SavingsPlanRecord[]>([]);
  const [openedResult, setOpenedResult] = useState<SavingsPlanRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [opening, setOpening] = useState(false);
  const [payingPlanId, setPayingPlanId] = useState<number | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [paymentNotice, setPaymentNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const t = STRINGS[lang];

  useEffect(() => {
    const l = savedLang();
    setLang(l);
    applyDocLang(l);
    if (typeof window !== "undefined") {
      const amtParam = new URLSearchParams(window.location.search).get("amount");
      const parsed = amtParam ? Number(amtParam) : NaN;
      if (Number.isFinite(parsed) && parsed > 0) {
        setMonthlyRemit(parsed);
      }
    }
  }, []);

  useEffect(() => {
    if (email && holderName === "Rahim Uddin") {
      const prefix = email.split("@")[0].replace(/[._-]+/g, " ").trim();
      if (prefix.length >= 2) {
        setHolderName(prefix.replace(/\b\w/g, (c) => c.toUpperCase()));
      }
    }
  }, [email, holderName]);

  const switchLang = (l: Lang) => {
    setLang(l);
    window.localStorage.setItem("xpay-lang", l);
    applyDocLang(l);
  };

  const fetchRecommendation = useCallback(async () => {
    if (!isAuthenticated || monthlyRemit <= 0) return;
    setBusy(true);
    setError(null);
    try {
      const customVal = Number(customDps);
      const data = await recommendSavings({
        monthly_remittance_source: monthlyRemit,
        savings_ratio: savingsRatio,
        monthly_dps_bdt:
          customDps.trim() && Number.isFinite(customVal) && customVal > 0
            ? customVal
            : undefined,
        tenure_months: tenureMonths,
      });
      setRec(data);
      const best = data.options.find((o) => o.recommended) ?? data.options[0];
      if (best) setSelectedTierId(best.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not calculate DPS plan");
    } finally {
      setBusy(false);
    }
  }, [isAuthenticated, monthlyRemit, savingsRatio, customDps, tenureMonths]);

  const fetchPlans = useCallback(async () => {
    if (!isAuthenticated) return;
    try {
      const list = await listSavingsPlans();
      setPlans(list);
    } catch {
      /* non-fatal */
    }
  }, [isAuthenticated]);

  useEffect(() => {
    if (isAuthenticated) {
      fetchRecommendation();
      fetchPlans();
    }
  }, [isAuthenticated, fetchRecommendation, fetchPlans]);

  const handleSavePlan = async () => {
    if (role === "guest") return;
    setSaving(true);
    setSavedNotice(null);
    setError(null);
    try {
      const customVal = Number(customDps);
      const saved = await createSavingsPlan({
        monthly_remittance_source: monthlyRemit,
        savings_ratio: savingsRatio,
        monthly_dps_bdt:
          customDps.trim() && Number.isFinite(customVal) && customVal > 0
            ? customVal
            : undefined,
        tenure_months: tenureMonths,
        selected_tier_id: selectedTierId || undefined,
      });
      setPlans((prev) => [saved, ...prev]);
      setSavedNotice(t.savings.savedBanner);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save DPS record");
    } finally {
      setSaving(false);
    }
  };

  const handleOpenDps = async (e: React.FormEvent) => {
    e.preventDefault();
    if (role === "guest" || !rec) return;
    setOpening(true);
    setError(null);
    setSavedNotice(null);
    try {
      const customVal = Number(customDps);
      const opened = await openDpsAccount({
        monthly_remittance_source: monthlyRemit,
        savings_ratio: savingsRatio,
        monthly_dps_bdt:
          customDps.trim() && Number.isFinite(customVal) && customVal > 0
            ? customVal
            : undefined,
        tenure_months: tenureMonths,
        tier_id: selectedTierId || rec.recommended_tier_id || "bank_formal_dps",
        account_holder_name: holderName,
        nominee_name: nomineeName,
        nominee_relation: nomineeRelation,
        payout_account: payoutAccount,
        auto_fund_from_remittance: autoFund,
      });
      setOpenedResult(opened);
      if (opened.status !== "BLOCKED") {
        setPlans((prev) => [opened, ...prev]);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message === "API_UNREACHABLE"
            ? t.apiDown
            : err.message
          : "Could not open DPS account",
      );
    } finally {
      setOpening(false);
    }
  };

  const handleOpenExistingPlan = async (planId: number) => {
    if (role === "guest") return;
    setOpening(true);
    setError(null);
    try {
      const opened = await openSavedPlan(planId, {
        account_holder_name: holderName,
        nominee_name: nomineeName,
        nominee_relation: nomineeRelation,
        payout_account: payoutAccount,
        auto_fund_from_remittance: autoFund,
      });
      setOpenedResult(opened);
      if (opened.status !== "BLOCKED") {
        setPlans((prev) => prev.map((p) => (p.id === planId ? opened : p)));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open saved DPS plan");
    } finally {
      setOpening(false);
    }
  };

  const handleDeletePlan = async (id: number) => {
    try {
      await deleteSavingsPlan(id);
      setPlans((prev) => prev.filter((p) => p.id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete plan");
    }
  };

  const handlePayInstallment = async (plan: SavingsPlanRecord) => {
    if (role === "guest" || payingPlanId !== null) return;
    setPayingPlanId(plan.id);
    setError(null);
    setPaymentNotice(null);
    try {
      const payment = await payDpsInstallment(plan.id);
      setPlans((prev) =>
        prev.map((savedPlan) =>
          savedPlan.id === plan.id
            ? { ...savedPlan, installments_paid: payment.installment_number }
            : savedPlan,
        ),
      );
      setPaymentNotice(
        t.savings.paymentSuccess(
          payment.installment_number,
          fmtBDT(payment.amount_bdt),
        ),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not record installment");
    } finally {
      setPayingPlanId(null);
    }
  };

  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F4F7FB]">
        <Loader2 className="animate-spin text-[var(--xpay-primary)]" size={32} />
      </div>
    );
  }
  if (!isAuthenticated) return null;

  const selectedOption =
    rec?.options.find((o) => o.id === selectedTierId) ?? rec?.options[0];

  return (
    <div className="xpay-shell min-h-screen flex flex-col">
      <SavingsTopBar lang={lang} onLang={switchLang} />
      <main className="flex-1 xpay-container py-8 space-y-6">
        <div>
          <span className="inline-flex items-center gap-2 rounded-full border border-[#DCE3EC] bg-white px-3 py-1 text-xs font-medium text-[var(--xpay-primary)]">
            <PiggyBank size={14} /> {t.savings.eyebrow}
          </span>
          <h1 className="mt-3 text-[28px] font-bold tracking-tight text-[#0C2340]">
            {t.savings.title}
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-[#64748B]">
            {t.savings.lead}
          </p>
        </div>

        <div className="grid gap-6 lg:grid-cols-[380px_minmax(0,1fr)] items-start">
          {/* Controls card */}
          <section className="xpay-card p-6 space-y-5">
            <div>
              <label className="block text-xs font-semibold text-[#0C2340] mb-1.5">
                {t.savings.monthlyRemitLabel} (AED)
              </label>
              <input
                type="number"
                min={50}
                step={50}
                value={monthlyRemit}
                onChange={(e) => setMonthlyRemit(Number(e.target.value) || 0)}
                className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] xpay-mono focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
              />
            </div>

            <div>
              <p className="text-xs font-semibold text-[#0C2340] mb-2">
                {t.savings.savingsRatioLabel}
              </p>
              <div className="grid grid-cols-3 gap-2">
                {[0.1, 0.15, 0.25].map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => {
                      setSavingsRatio(r);
                      setCustomDps("");
                    }}
                    className={`rounded-lg border py-2 text-xs font-semibold transition ${
                      !customDps && savingsRatio === r
                        ? "border-[var(--xpay-primary)] bg-blue-50 text-[#0C2340]"
                        : "border-[#DCE3EC] bg-white text-[#64748B] hover:border-[#C7D2DF]"
                    }`}
                  >
                    {Math.round(r * 100)}%
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#0C2340] mb-1.5">
                {t.savings.customDpsLabel}
              </label>
              <input
                type="number"
                min={500}
                step={100}
                placeholder="e.g. 5000"
                value={customDps}
                onChange={(e) => setCustomDps(e.target.value)}
                className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] xpay-mono focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
              />
            </div>

            <div>
              <p className="text-xs font-semibold text-[#0C2340] mb-2">
                {t.savings.tenureLabel}
              </p>
              <div className="grid grid-cols-4 gap-2">
                {[12, 24, 36, 60].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setTenureMonths(m)}
                    className={`rounded-lg border py-2 text-xs font-semibold transition ${
                      tenureMonths === m
                        ? "border-[var(--xpay-primary)] bg-blue-50 text-[#0C2340]"
                        : "border-[#DCE3EC] bg-white text-[#64748B] hover:border-[#C7D2DF]"
                    }`}
                  >
                    {m}m
                  </button>
                ))}
              </div>
            </div>

            {error && (
              <div className="rounded-lg border border-[#B42318]/20 bg-[#FDECEA] p-3 text-xs text-[#B42318]">
                {error}
              </div>
            )}

            <div className="space-y-2 pt-2">
              <button
                type="button"
                onClick={fetchRecommendation}
                disabled={busy}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-[#DCE3EC] bg-white text-sm font-semibold text-[#0C2340] hover:border-[#C7D2DF]"
              >
                {busy && <Loader2 size={14} className="animate-spin" />}
                {t.savings.calculateBtn}
              </button>

              <button
                type="button"
                onClick={handleSavePlan}
                disabled={saving || role === "guest" || !rec}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-[var(--xpay-primary)]/40 bg-blue-50 text-sm font-semibold text-[var(--xpay-primary)] hover:bg-[#DCEAFE] disabled:opacity-40"
              >
                {saving ? (
                  <>
                    <Loader2 size={14} className="animate-spin" />
                    {t.savings.savingPlan}
                  </>
                ) : (
                  <>
                    <Check size={15} />
                    {t.savings.savePlanBtn}
                  </>
                )}
              </button>

              {role === "guest" && (
                <p className="text-xs text-[#B45309]">{t.savings.guestNote}</p>
              )}
              {savedNotice && (
                <p className="text-xs font-medium text-[#067647]">
                  {savedNotice}
                </p>
              )}
            </div>
          </section>

          {/* Results + Open DPS + Saved Data Records */}
          <div className="space-y-6">
            {openedResult && (
              <div
                className={`rounded-xl border p-5 ${
                  openedResult.status === "OPENED"
                    ? "border-[#067647]/30 bg-[#E7F6EE]"
                    : openedResult.status === "BLOCKED"
                      ? "border-[#B42318]/30 bg-[#FDECEA]"
                      : "border-[#B45309]/30 bg-[#FDF1E3]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p
                    className={`flex items-center gap-2 text-sm font-bold ${
                      openedResult.status === "OPENED"
                        ? "text-[#067647]"
                        : openedResult.status === "BLOCKED"
                          ? "text-[#B42318]"
                          : "text-[#B45309]"
                    }`}
                  >
                    {openedResult.status === "OPENED" ? (
                      <>
                        <BadgeCheck size={18} /> {t.savings.openedSuccessTitle}
                      </>
                    ) : openedResult.status === "BLOCKED" ? (
                      <>
                        <Shield size={18} /> {t.savings.openedBlockedTitle}
                      </>
                    ) : (
                      <>
                        <Shield size={18} /> {t.savings.openedReviewTitle}
                      </>
                    )}
                  </p>
                  {openedResult.account_ref && (
                    <span className="rounded-full bg-white border border-[#067647]/30 px-3 py-1 text-xs font-mono font-semibold text-[#0C2340]">
                      {t.savings.accountRefLabel}: {openedResult.account_ref}
                    </span>
                  )}
                </div>
                {openedResult.status === "OPENED" && (
                  <div className="mt-3 grid gap-2 sm:grid-cols-3 text-xs text-[#0C2340]">
                    <div>
                      <span className="text-[#64748B]">Partner:</span>{" "}
                      <strong>
                        {openedResult.partner_institution ||
                          openedResult.recommended_tier}
                      </strong>
                    </div>
                    <div>
                      <span className="text-[#64748B]">Installment:</span>{" "}
                      <strong className="xpay-mono">
                        {fmtBDT(openedResult.monthly_dps_bdt)}/mo (
                        {openedResult.tenure_months}m)
                      </strong>
                    </div>
                    <div>
                      <span className="text-[#64748B]">Nominee:</span>{" "}
                      <strong>
                        {openedResult.nominee_name} (
                        {openedResult.nominee_relation})
                      </strong>
                    </div>
                  </div>
                )}
              </div>
            )}

            {rec && (
              <>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="xpay-card p-5">
                    <p className="text-xs font-semibold text-[#64748B]">
                      {t.savings.recommendedMonthlyLabel}
                    </p>
                    <p className="mt-1 text-2xl font-bold text-[#0C2340] xpay-mono">
                      {fmtBDT(rec.recommended_monthly_dps_bdt)}
                    </p>
                    <p className="mt-1 text-xs text-[#64748B]">
                      {rec.tenure_months} {t.savings.monthsUnit}
                    </p>
                  </div>
                  <div className="xpay-card p-5">
                    <p className="text-xs font-semibold text-[#64748B]">
                      {t.savings.projectedMaturityLabel}
                    </p>
                    <p className="mt-1 text-2xl font-bold text-[#067647] xpay-mono">
                      {fmtBDT(rec.projected_maturity_bdt)}
                    </p>
                    <p className="mt-1 text-xs text-[#64748B]">
                      {rec.recommended_tier}
                    </p>
                  </div>
                  <div className="xpay-card p-5">
                    <p className="text-xs font-semibold text-[#64748B]">
                      {t.savings.incentiveBoostLabel}
                    </p>
                    <p className="mt-1 text-2xl font-bold text-[var(--xpay-primary)] xpay-mono">
                      {fmtBDT(rec.incentive_boost_over_tenure_bdt)}
                    </p>
                    <p className="mt-1 text-xs text-[#64748B]">
                      {fmtBDT(rec.monthly_govt_incentive_bdt)} / mo
                    </p>
                  </div>
                </div>

                <section className="xpay-card p-6 space-y-3">
                  <h2 className="text-base font-bold text-[#0C2340]">
                    {t.savings.optionsTitle}
                  </h2>
                  <div className="space-y-3">
                    {rec.options.map((opt) => {
                      const isSelected = selectedTierId === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setSelectedTierId(opt.id)}
                          className={`w-full rounded-xl border p-4 text-left transition ${
                            isSelected
                              ? "border-[var(--xpay-primary)] bg-blue-50"
                              : "border-[#DCE3EC] bg-white hover:border-[#C7D2DF]"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <div className="flex items-center gap-2">
                                <span className="text-sm font-semibold text-[#0C2340]">
                                  {opt.name}
                                </span>
                                {opt.recommended && (
                                  <span className="rounded-full bg-blue-50 border border-[var(--xpay-primary)]/30 px-2 py-0.5 text-[11px] font-semibold text-[var(--xpay-primary)]">
                                    {t.recommended}
                                  </span>
                                )}
                                <span className="rounded-full bg-[#F4F7FB] border border-[#DCE3EC] px-2 py-0.5 text-[11px] font-mono text-[#0C2340]">
                                  {opt.annual_rate_pct.toFixed(2)}% p.a.
                                </span>
                              </div>
                              <p className="mt-1 text-xs text-[#64748B]">
                                {opt.description}
                                {opt.partner_institution
                                  ? ` · ${opt.partner_institution}`
                                  : ""}
                              </p>
                            </div>
                            <div className="text-right">
                              <p className="text-lg font-bold text-[#0C2340] xpay-mono">
                                {fmtBDT(opt.projected_maturity_bdt)}
                              </p>
                              <p className="text-xs text-[#067647]">
                                +{fmtBDT(opt.estimated_profit_bdt)} profit
                              </p>
                            </div>
                          </div>
                          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-[#64748B]">
                            <span className="rounded bg-[#FFF4E0] px-2 py-0.5 text-[#B45309] font-medium">
                              {t.savings.fundedByIncentive(
                                opt.incentive_share_of_deposit_pct,
                              )}
                            </span>
                            {!opt.eligible && opt.ineligible_reason && (
                              <span className="text-[#B42318]">
                                Note: {opt.ineligible_reason}
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </section>

                {/* Open DPS Account Form */}
                <section className="xpay-card p-6 space-y-4">
                  <div>
                    <h2 className="text-base font-bold text-[#0C2340]">
                      {t.savings.openSectionTitle}
                    </h2>
                    <p className="mt-1 text-xs text-[#64748B]">
                      {t.savings.openSectionLead}
                    </p>
                  </div>
                  <form onSubmit={handleOpenDps} className="space-y-4">
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <label className="block text-xs font-semibold text-[#0C2340] mb-1">
                          {t.savings.holderLabel}
                        </label>
                        <input
                          required
                          minLength={2}
                          value={holderName}
                          onChange={(e) => setHolderName(e.target.value)}
                          className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#0C2340] mb-1">
                          {t.savings.payoutAccountLabel}
                        </label>
                        <input
                          required
                          minLength={4}
                          value={payoutAccount}
                          onChange={(e) => setPayoutAccount(e.target.value)}
                          className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#0C2340] mb-1">
                          {t.savings.nomineeLabel}
                        </label>
                        <input
                          required
                          minLength={2}
                          value={nomineeName}
                          onChange={(e) => setNomineeName(e.target.value)}
                          className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#0C2340] mb-1">
                          {t.savings.relationLabel}
                        </label>
                        <input
                          value={nomineeRelation}
                          onChange={(e) => setNomineeRelation(e.target.value)}
                          className="w-full rounded-lg border border-[#DCE3EC] bg-white px-3 py-2 text-sm text-[#0C2340] focus:border-[var(--xpay-primary)] focus:ring-2 focus:ring-[var(--xpay-primary)]/20 outline-none"
                        />
                      </div>
                    </div>

                    <div className="space-y-1">
                      <label className="flex items-center gap-2 text-xs text-[#33415C] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={autoFund}
                          onChange={(e) => setAutoFund(e.target.checked)}
                          className="accent-[var(--xpay-primary)]"
                        />
                        <span>{t.savings.autoFundLabel}</span>
                      </label>
                      <p className="pl-5 text-[11px] text-[#64748B]">
                        {t.savings.autoFundDemoNote}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                      <div className="text-xs text-[#64748B]">
                        Selected:{" "}
                        <strong className="text-[#0C2340]">
                          {selectedOption?.name}
                        </strong>{" "}
                        ·{" "}
                        <span className="xpay-mono">
                          {fmtBDT(selectedOption?.monthly_deposit_bdt)}/mo
                        </span>
                      </div>
                      <button
                        type="submit"
                        disabled={
                          opening ||
                          role === "guest" ||
                          !selectedOption?.eligible
                        }
                        className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-[var(--xpay-primary)] px-6 text-sm font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-40"
                      >
                        {opening ? (
                          <>
                            <Loader2 size={15} className="animate-spin" />
                            {t.savings.openingDps}
                          </>
                        ) : (
                          <>
                            <BadgeCheck size={16} />
                            {t.savings.openDpsBtn}
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                </section>
              </>
            )}

            {/* Saved Data Records & Opened DPS Accounts */}
            <section className="xpay-card p-6 space-y-3">
              <h2 className="text-base font-bold text-[#0C2340]">
                {t.savings.savedRecordsTitle}
              </h2>
              <p className="text-xs text-[#64748B]">{t.savings.paymentDisclaimer}</p>
              {paymentNotice && (
                <p className="rounded-lg border border-[#067647]/20 bg-[#E7F6EE] p-3 text-xs font-medium text-[#067647]">
                  {paymentNotice}
                </p>
              )}
              {plans.length === 0 ? (
                <p className="text-sm text-[#64748B]">{t.savings.noRecords}</p>
              ) : (
                <div className="space-y-2">
                  {plans.map((p) => {
                    const isOpened = p.status === "OPENED";
                    const isReview = p.status === "REVIEW_PENDING";
                    return (
                      <div
                        key={p.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#DCE3EC] bg-[#F4F7FB] p-4"
                      >
                        <div className="space-y-0.5">
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold border ${
                                isOpened
                                  ? "bg-[#E7F6EE] text-[#067647] border-[#067647]/30"
                                  : isReview
                                    ? "bg-[#FDF1E3] text-[#B45309] border-[#B45309]/30"
                                    : "bg-white text-[#64748B] border-[#DCE3EC]"
                              }`}
                            >
                              {isOpened
                                ? t.savings.statusOpened
                                : isReview
                                  ? t.savings.statusReview
                                  : t.savings.statusPlanned}
                            </span>
                            <p className="text-sm font-semibold text-[#0C2340]">
                              {p.recommended_tier} · {p.tenure_months}{" "}
                              {t.savings.monthsUnit}
                            </p>
                            {p.account_ref && (
                              <span className="text-xs font-mono text-[var(--xpay-primary)]">
                                {p.account_ref}
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-[#64748B] xpay-mono">
                            {fmtCurrency(
                              p.monthly_remittance_source,
                              p.source_currency,
                            )}
                            /mo → Save {fmtBDT(p.monthly_dps_bdt)}/mo → Maturity{" "}
                            {fmtBDT(p.projected_maturity_bdt)}
                            {p.nominee_name
                              ? ` · Nominee: ${p.nominee_name}`
                              : ""}
                          </p>
                          {isOpened && (
                            <p className="text-xs font-medium text-[#33415C]">
                              {t.savings.installmentsPaid(
                                p.installments_paid ?? 0,
                                p.tenure_months,
                              )}
                            </p>
                          )}
                        </div>
                        {role !== "guest" && (
                          <div className="flex items-center gap-2">
                            {isOpened &&
                              (p.installments_paid ?? 0) < p.tenure_months && (
                                <button
                                  type="button"
                                  onClick={() => handlePayInstallment(p)}
                                  disabled={payingPlanId !== null}
                                  className="inline-flex items-center gap-1 rounded-lg bg-[var(--xpay-primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-40"
                                >
                                  {payingPlanId === p.id ? (
                                    <Loader2 size={13} className="animate-spin" />
                                  ) : (
                                    <Check size={13} />
                                  )}{" "}
                                  {payingPlanId === p.id
                                    ? t.savings.payingInstallment
                                    : t.savings.payInstallmentBtn}
                                </button>
                              )}
                            {p.status === "PLANNED" && (
                              <button
                                type="button"
                                onClick={() => handleOpenExistingPlan(p.id)}
                                disabled={opening}
                                className="inline-flex items-center gap-1 rounded-lg bg-[var(--xpay-primary)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[var(--xpay-primary-hover)] disabled:opacity-40"
                              >
                                <BadgeCheck size={13} />{" "}
                                {t.savings.openSavedPlanBtn}
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => handleDeletePlan(p.id)}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE3EC] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#B42318] hover:bg-[#FDECEA]"
                            >
                              <Trash2 size={13} /> {t.savings.deleteBtn}
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            {/* Disclaimer */}
            <div className="rounded-xl border border-[#F59E0B]/30 bg-[#FFF9EB] p-4 flex items-start gap-3">
              <AlertTriangle
                size={18}
                className="text-[#B45309] shrink-0 mt-0.5"
              />
              <div className="text-xs leading-relaxed text-[#33415C]">
                <p className="font-semibold text-[#B45309]">
                  {t.savings.disclaimerTitle}
                </p>
                <p className="mt-1">
                  {rec?.disclaimer || t.kbDisclaimerBody}
                </p>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
