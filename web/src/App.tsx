import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { BarChart3, Bell, Bot, BookOpen, Briefcase, Building2, CalendarCheck, ClipboardList, CreditCard, Database, FileCheck2, FileUp, Gift, GitCompare, GraduationCap, Heart,
  IndianRupee, LayoutDashboard, Layers, LifeBuoy, ListOrdered, Scale, School, Settings, ShieldCheck, Table2, Target, User, UserCog, Users, Wallet, Wrench, Calculator } from "lucide-react";
import { RequireAuth } from "@/lib/auth";
import { PublicLayout } from "@/components/layout/PublicLayout";
import { AppShell, type NavSection } from "@/components/layout/AppShell";
import { PageLoader } from "@/components/ui/feedback";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { HomePage } from "@/pages/public/Home";
import { AdmissionAnalysisPage, ComparePage, CutoffExplorerPage, RankPredictorPage, SeatMatrixPage } from "@/pages/public/Tools";
import { CollegeDetailPage, CollegeFinderPage, StatePage } from "@/pages/public/Colleges";
import { AboutPage, AiMentorLanding, BlogPage, BlogPostPage, ContactPage, CounsellingLanding, DataSourcesPage, DocumentLanding, FaqPage, HowItWorksPage, LegalPage,
  MentorDetailPage, MentorsPage, NotFoundPage, PreparationLanding, PricingPage } from "@/pages/public/Content";
import { ForgotPasswordPage, LoginPage, RegisterPage } from "@/pages/public/Auth";

// Authenticated areas are code-split: public visitors never download portal/admin code.
const SC = () => import("@/pages/app/StudentCore");
const SW = () => import("@/pages/app/StudentWork");
const SA = () => import("@/pages/app/StudentAccount");
const PO = () => import("@/pages/portals/Portals");
const AD = () => import("@/pages/admin/Admin");
const L = <M,>(loader: () => Promise<M>, name: keyof M) => lazy(async () => ({ default: (await loader())[name] as unknown as React.ComponentType }));

const P = {
  Dashboard: L(SC, "DashboardPage"), Profile: L(SC, "ProfilePage"), Analysis: L(SC, "AnalysisPage"), Fees: L(SC, "FeesCalculatorPage"), Eligibility: L(SC, "EligibilityPage"),
  Saved: L(SC, "SavedCollegesPage"), Notifications: L(SC, "NotificationsPage"), Rank: L(SC, "AppRankPredictor"), Colleges: L(SC, "AppColleges"), College: L(SC, "AppCollegeDetail"),
  Compare: L(SC, "AppCompare"), Cutoffs: L(SC, "AppCutoffs"), Seats: L(SC, "AppSeatMatrix"),
  Choice: L(SW, "ChoiceFillingPage"), Counselling: L(SW, "CounsellingPage"), Documents: L(SW, "DocumentsPage"), Mentor: L(SW, "AiMentorPage"),
  Prep: L(SA, "PrepPage"), Attempt: L(SA, "TestAttemptPage"), Appointments: L(SA, "AppointmentsPage"), Plans: L(SA, "PlansPage"), Checkout: L(SA, "CheckoutPage"), Payments: L(SA, "PaymentsPage"),
  Referrals: L(SA, "ReferralsPage"), Support: L(SA, "SupportPage"), Ticket: L(SA, "TicketPage"), Settings: L(SA, "SettingsLayout"), Account: L(SA, "AccountSettings"),
  NotifSettings: L(SA, "NotificationSettings"), Privacy: L(SA, "PrivacySettings"), Family: L(SA, "FamilySettings"),
  ParentHome: L(PO, "ParentHome"), ParentStudent: L(PO, "ParentStudent"), MentorHome: L(PO, "MentorHome"), MentorStudent: L(PO, "MentorStudent"),
  Cases: L(PO, "CounsellorCases"), Case: L(PO, "CounsellorCase"), Review: L(PO, "ReviewQueue"),
  AdminDash: L(AD, "AdminDashboard"), Modules: L(AD, "ResourceIndex"), RList: L(AD, "ResourceList"), REdit: L(AD, "ResourceEdit"), Imports: L(AD, "ImportCenter"), ImportJob: L(AD, "ImportJobPage"),
  DataQ: L(AD, "DataQualityPage"), Users: L(AD, "UsersPage"), User: L(AD, "UserDetail"), Roles: L(AD, "RolesPage"), Finance: L(AD, "FinancePage"), AI: L(AD, "AiAdminPage"),
  ATicket: L(AD, "AdminTicket"), Dpdp: L(AD, "DpdpPage"), System: L(AD, "SystemPage"), RuleBooks: L(AD, "StateRuleBooksAdminPage"),
};

const STUDENT_NAV: NavSection[] = [
  { items: [{ to: "/app", label: "Overview", icon: LayoutDashboard, end: true }, { to: "/app/profile", label: "My profile", icon: User }, { to: "/app/mentor", label: "AI mentor", icon: Bot }] },
  { title: "Admission intelligence", items: [{ to: "/app/rank-predictor", label: "Rank predictor", icon: Calculator }, { to: "/app/analysis", label: "Admission analysis", icon: Scale },
    { to: "/app/eligibility", label: "Eligibility", icon: ShieldCheck }, { to: "/app/colleges", label: "Explore colleges", icon: School }, { to: "/app/compare", label: "Compare colleges", icon: GitCompare },
    { to: "/app/saved", label: "Saved colleges", icon: Heart }, { to: "/app/cutoffs", label: "Cutoff & allotment", icon: Table2 }, { to: "/app/seat-matrix", label: "Seat matrix", icon: Layers },
    { to: "/app/fees", label: "Fees calculator", icon: IndianRupee }] },
  { title: "Counselling", items: [{ to: "/app/choice-filling", label: "Choice filling", icon: ListOrdered }, { to: "/app/counselling", label: "Counselling tracker", icon: ClipboardList },
    { to: "/app/documents", label: "Documents", icon: FileCheck2 }] },
  { title: "Grow", items: [{ to: "/app/prep", label: "Preparation & tests", icon: GraduationCap }, { to: "/app/appointments", label: "Mentors & appointments", icon: CalendarCheck }] },
  { title: "Account", items: [{ to: "/app/notifications", label: "Notifications", icon: Bell }, { to: "/app/payments", label: "Payments & plans", icon: CreditCard }, { to: "/app/referrals", label: "Refer & earn", icon: Gift },
    { to: "/app/support", label: "Help & support", icon: LifeBuoy }, { to: "/app/settings/account", label: "Settings", icon: Settings }] },
];
const ADMIN_NAV: NavSection[] = [
  { items: [{ to: "/admin", label: "Overview", icon: LayoutDashboard, end: true }, { to: "/admin/modules", label: "All modules", icon: Layers }] },
  { title: "Data", items: [{ to: "/admin/r/colleges", label: "Colleges", icon: Building2, perm: "data:read" }, { to: "/admin/r/cutoffs", label: "Cutoffs", icon: Table2, perm: "data:read" },
    { to: "/admin/r/seat_matrix", label: "Seat matrix", icon: Layers, perm: "data:read" }, { to: "/admin/r/fees", label: "Fees", icon: IndianRupee, perm: "data:read" },
    { to: "/admin/imports", label: "Import centre", icon: FileUp, perm: "data:import" }, { to: "/admin/data-quality", label: "Completeness & sources", icon: Database, perm: "data:read" },
    { to: "/admin/r/counselling_events", label: "Counselling schedule", icon: CalendarCheck, perm: "data:read" }, { to: "/admin/r/eligibility_rules", label: "Eligibility rules", icon: ShieldCheck, perm: "data:read" },
    { to: "/admin/rule-books", label: "State rule books", icon: BookOpen, perm: "data:read" }] },
  { title: "People", items: [{ to: "/admin/users", label: "Users", icon: Users, perm: "users:read" }, { to: "/admin/roles", label: "Roles", icon: UserCog, perm: "roles:manage" },
    { to: "/admin/r/mentor_profiles", label: "Mentors", icon: Briefcase, perm: "mentors:manage" }, { to: "/admin/review", label: "Document review", icon: FileCheck2, perm: "documents:review" },
    { to: "/admin/r/tickets", label: "Support tickets", icon: LifeBuoy, perm: "support:manage" }, { to: "/admin/dpdp", label: "DPDP requests", icon: ShieldCheck, perm: "dpdp:manage" }] },
  { title: "Business", items: [{ to: "/admin/finance", label: "Revenue & finance", icon: Wallet, perm: "finance:read" }, { to: "/admin/r/plans", label: "Plans & pricing", icon: CreditCard, perm: "finance:read" },
    { to: "/admin/r/coupons", label: "Coupons", icon: Gift, perm: "finance:read" }, { to: "/admin/r/leads", label: "Leads (CRM)", icon: Target, perm: "crm:manage" },
    { to: "/admin/r/blog_posts", label: "Blog & SEO", icon: BookOpen, perm: "content:write" }] },
  { title: "Platform", items: [{ to: "/admin/ai", label: "AI management", icon: Bot, perm: "ai:manage" }, { to: "/admin/system", label: "System & integrations", icon: Wrench, perm: "system:manage" },
    { to: "/admin/r/audit_logs", label: "Audit log", icon: BarChart3, perm: "audit:read" }] },
];

function ScrollTop() {
  const { pathname } = useLocation();
  useEffect(() => { if (typeof window !== "undefined") window.scrollTo(0, 0); }, [pathname]);
  return null;
}

function S({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  return <ErrorBoundary resetKey={pathname}><Suspense fallback={<PageLoader />}>{children}</Suspense></ErrorBoundary>;
}

export function App() {
  return (
    <>
      <ScrollTop />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route index element={<HomePage />} />
          <Route path="rank-predictor" element={<RankPredictorPage />} />
          <Route path="admission-analysis" element={<AdmissionAnalysisPage />} />
          <Route path="colleges" element={<CollegeFinderPage />} />
          <Route path="colleges/:slug" element={<CollegeDetailPage />} />
          <Route path="states/:slug" element={<StatePage />} />
          <Route path="compare" element={<ComparePage />} />
          <Route path="cutoffs" element={<CutoffExplorerPage />} />
          <Route path="seat-matrix" element={<SeatMatrixPage />} />
          <Route path="ai-mentor" element={<AiMentorLanding />} />
          <Route path="counselling" element={<CounsellingLanding />} />
          <Route path="document-assistance" element={<DocumentLanding />} />
          <Route path="preparation" element={<PreparationLanding />} />
          <Route path="mentors" element={<MentorsPage />} />
          <Route path="mentors/:id" element={<MentorDetailPage />} />
          <Route path="pricing" element={<PricingPage />} />
          <Route path="faq" element={<FaqPage />} />
          <Route path="blog" element={<BlogPage />} />
          <Route path="blog/:slug" element={<BlogPostPage />} />
          <Route path="resources" element={<BlogPage kind="resource" />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="how-it-works" element={<HowItWorksPage />} />
          <Route path="contact" element={<ContactPage />} />
          <Route path="data-sources" element={<DataSourcesPage />} />
          <Route path="privacy" element={<LegalPage doc="privacy" />} />
          <Route path="terms" element={<LegalPage doc="terms" />} />
          <Route path="refund-policy" element={<LegalPage doc="refund-policy" />} />
          <Route path="login" element={<LoginPage />} />
          <Route path="register" element={<RegisterPage />} />
          <Route path="forgot-password" element={<ForgotPasswordPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>

        <Route path="app" element={<RequireAuth perm="portal:student"><AppShell sections={STUDENT_NAV} portal="Student" /></RequireAuth>}>
          <Route index element={<S><P.Dashboard /></S>} />
          <Route path="profile" element={<S><P.Profile /></S>} />
          <Route path="mentor" element={<S><P.Mentor /></S>} />
          <Route path="mentor/:id" element={<S><P.Mentor /></S>} />
          <Route path="rank-predictor" element={<S><P.Rank /></S>} />
          <Route path="analysis" element={<S><P.Analysis /></S>} />
          <Route path="eligibility" element={<S><P.Eligibility /></S>} />
          <Route path="colleges" element={<S><P.Colleges /></S>} />
          <Route path="colleges/:slug" element={<S><P.College /></S>} />
          <Route path="compare" element={<S><P.Compare /></S>} />
          <Route path="saved" element={<S><P.Saved /></S>} />
          <Route path="cutoffs" element={<S><P.Cutoffs /></S>} />
          <Route path="seat-matrix" element={<S><P.Seats /></S>} />
          <Route path="fees" element={<S><P.Fees /></S>} />
          <Route path="choice-filling" element={<S><P.Choice /></S>} />
          <Route path="counselling" element={<S><P.Counselling /></S>} />
          <Route path="documents" element={<S><P.Documents /></S>} />
          <Route path="prep" element={<S><P.Prep /></S>} />
          <Route path="prep/attempt/:aid" element={<S><P.Attempt /></S>} />
          <Route path="appointments" element={<S><P.Appointments /></S>} />
          <Route path="notifications" element={<S><P.Notifications /></S>} />
          <Route path="plans" element={<S><P.Plans /></S>} />
          <Route path="checkout" element={<S><P.Checkout /></S>} />
          <Route path="payments" element={<S><P.Payments /></S>} />
          <Route path="referrals" element={<S><P.Referrals /></S>} />
          <Route path="support" element={<S><P.Support /></S>} />
          <Route path="support/:id" element={<S><P.Ticket /></S>} />
          <Route path="settings" element={<S><P.Settings /></S>}>
            <Route index element={<Navigate to="account" replace />} />
            <Route path="account" element={<S><P.Account /></S>} />
            <Route path="notifications" element={<S><P.NotifSettings /></S>} />
            <Route path="privacy" element={<S><P.Privacy /></S>} />
            <Route path="family" element={<S><P.Family /></S>} />
          </Route>
        </Route>

        <Route path="parent" element={<RequireAuth perm="portal:parent"><AppShell portal="Parent / guardian" sections={[{ items: [{ to: "/parent", label: "My students", icon: Users, end: true }, { to: "/app/support", label: "Support", icon: LifeBuoy }] }]} /></RequireAuth>}>
          <Route index element={<S><P.ParentHome /></S>} />
          <Route path="students/:id" element={<S><P.ParentStudent /></S>} />
        </Route>
        <Route path="mentor" element={<RequireAuth perm="portal:mentor"><AppShell portal="Mentor" sections={[{ items: [{ to: "/mentor", label: "Dashboard", icon: LayoutDashboard, end: true }] }]} /></RequireAuth>}>
          <Route index element={<S><P.MentorHome /></S>} />
          <Route path="students/:id" element={<S><P.MentorStudent /></S>} />
        </Route>
        <Route path="counsellor" element={<RequireAuth perm="portal:counsellor"><AppShell portal="Counsellor" sections={[{ items: [{ to: "/counsellor", label: "My cases", icon: ClipboardList, end: true }, { to: "/counsellor/review", label: "Document review", icon: FileCheck2 }] }]} /></RequireAuth>}>
          <Route index element={<S><P.Cases /></S>} />
          <Route path="cases/:id" element={<S><P.Case /></S>} />
          <Route path="review" element={<S><P.Review /></S>} />
        </Route>

        <Route path="admin" element={<RequireAuth perm="portal:admin"><AppShell portal="Admin control centre" sections={ADMIN_NAV} /></RequireAuth>}>
          <Route index element={<S><P.AdminDash /></S>} />
          <Route path="modules" element={<S><P.Modules /></S>} />
          <Route path="r/:name" element={<S><P.RList /></S>} />
          <Route path="r/:name/:id" element={<S><P.REdit /></S>} />
          <Route path="imports" element={<S><P.Imports /></S>} />
          <Route path="imports/:id" element={<S><P.ImportJob /></S>} />
          <Route path="data-quality" element={<S><P.DataQ /></S>} />
          <Route path="users" element={<S><P.Users /></S>} />
          <Route path="users/:id" element={<S><P.User /></S>} />
          <Route path="roles" element={<S><P.Roles /></S>} />
          <Route path="finance" element={<S><P.Finance /></S>} />
          <Route path="ai" element={<S><P.AI /></S>} />
          <Route path="review" element={<S><P.Review /></S>} />
          <Route path="tickets/:id" element={<S><P.ATicket /></S>} />
          <Route path="dpdp" element={<S><P.Dpdp /></S>} />
          <Route path="system" element={<S><P.System /></S>} />
          <Route path="rule-books" element={<S><P.RuleBooks /></S>} />
        </Route>
      </Routes>
    </>
  );
}
