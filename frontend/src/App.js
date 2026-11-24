import { useEffect } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Show, SignIn, SignUp } from "@clerk/react";
import { Toaster } from "./components/ui/sonner";
import ClerkAuthProvider from "./components/auth/ClerkAuthProvider";
import { WorkspaceProvider, useWorkspace } from "./lib/workspace";
import Shell from "./components/Shell";
import AuthLayout from "./pages/AuthLayout";
import WorkspaceSelect from "./pages/WorkspaceSelect";
import Overview from "./pages/Overview";
import Customers from "./pages/Customers";
import CustomerNew from "./pages/CustomerNew";
import CustomerProfile from "./pages/CustomerProfile";
import ContactProfile from "./pages/ContactProfile";
import Projects from "./pages/Projects";
import Tasks from "./pages/Tasks";
import Requests from "./pages/Requests";
import NewRequest from "./pages/NewRequest";
import Approvals from "./pages/Approvals";
import ApprovalDetail from "./pages/ApprovalDetail";
import ContentCalendar from "./pages/ContentCalendar";
import Campaigns from "./pages/Campaigns";
import Reports from "./pages/Reports";
import Audit from "./pages/Audit";
import SettingsPage from "./pages/Settings";
import TeamPage from "./pages/Team";
import NotificationsPage from "./pages/Notifications";
import Platform from "./pages/Platform";
import { LangProvider } from "./lib/i18n";

function Gate({ side, children }) {
  const { me, ctx, active, error } = useWorkspace();
  if (error) return <div className="p-10 text-sm text-red-400" data-testid="workspace-error">{error}</div>;
  if (!me) return <div className="p-10 text-sm text-muted-foreground">Yükleniyor…</div>;
  if (!active) return <Navigate to="/workspaces" replace />;
  if (!ctx) return <div className="p-10 text-sm text-muted-foreground">Yükleniyor…</div>;
  if (side && ctx.side !== side) return <Navigate to={ctx.side === "client" ? "/c/home" : "/a/overview"} replace />;
  return <Shell>{children}</Shell>;
}

function Home() {
  const { me, ctx, active, error } = useWorkspace();
  if (error) return <div className="p-10 text-sm text-red-400">{error}</div>;
  if (!me) return <div className="p-10 text-sm text-muted-foreground">Yükleniyor…</div>;
  if (!active) return <Navigate to="/workspaces" replace />;
  if (!ctx) return <div className="p-10 text-sm text-muted-foreground">Yükleniyor…</div>;
  return <Navigate to={ctx.side === "client" ? "/c/home" : "/a/overview"} replace />;
}

function SignedOutRedirect() {
  useEffect(() => { localStorage.removeItem("bl_membership"); }, []);
  return <Navigate to="/sign-in" replace />;
}

function Protected({ children }) {
  return (
    <>
      <Show when="signed-in"><WorkspaceProvider>{children}</WorkspaceProvider></Show>
      <Show when="signed-out"><SignedOutRedirect /></Show>
    </>
  );
}

const A = (el) => <Protected><Gate side="agency">{el}</Gate></Protected>;
const C = (el) => <Protected><Gate side="client">{el}</Gate></Protected>;

function App() {
  return (
    <LangProvider>
    <BrowserRouter>
      <ClerkAuthProvider>
        <Routes>
          <Route path="/sign-in/*" element={<AuthLayout><SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp /></AuthLayout>} />
          <Route path="/sign-up/*" element={<AuthLayout><SignUp routing="path" path="/sign-up" signInUrl="/sign-in" /></AuthLayout>} />
          <Route path="/" element={<Protected><Home /></Protected>} />
          <Route path="/workspaces" element={<Protected><WorkspaceSelect /></Protected>} />
          <Route path="/a/overview" element={A(<Overview />)} />
          <Route path="/a/clients" element={A(<Customers />)} />
          <Route path="/a/clients/new" element={A(<CustomerNew />)} />
          <Route path="/a/clients/:id" element={A(<CustomerProfile />)} />
          <Route path="/a/clients/:id/contacts/:ctid" element={A(<ContactProfile />)} />
          <Route path="/a/projects" element={A(<Projects />)} />
          <Route path="/a/tasks" element={A(<Tasks />)} />
          <Route path="/a/requests" element={A(<Requests />)} />
          <Route path="/a/requests/new" element={A(<NewRequest />)} />
          <Route path="/a/approvals" element={A(<Approvals />)} />
          <Route path="/a/approvals/:id" element={A(<ApprovalDetail />)} />
          <Route path="/a/calendar" element={A(<ContentCalendar />)} />
          <Route path="/a/campaigns" element={A(<Campaigns />)} />
          <Route path="/a/reports" element={A(<Reports />)} />
          <Route path="/a/audit" element={A(<Audit />)} />
          <Route path="/a/settings" element={A(<SettingsPage />)} />
          <Route path="/a/team" element={A(<TeamPage />)} />
          <Route path="/a/notifications" element={A(<NotificationsPage />)} />
          <Route path="/a/platform" element={A(<Platform />)} />
          <Route path="/c/notifications" element={C(<NotificationsPage />)} />
          <Route path="/c/home" element={C(<Overview />)} />
          <Route path="/c/requests" element={C(<Requests />)} />
          <Route path="/c/requests/new" element={C(<NewRequest />)} />
          <Route path="/c/approvals" element={C(<Approvals />)} />
          <Route path="/c/approvals/:id" element={C(<ApprovalDetail />)} />
          <Route path="/c/calendar" element={C(<ContentCalendar />)} />
          <Route path="/c/team" element={C(<SettingsPage />)} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <Toaster richColors position="top-right" />
      </ClerkAuthProvider>
    </BrowserRouter>
    </LangProvider>
  );
}

export default App;
