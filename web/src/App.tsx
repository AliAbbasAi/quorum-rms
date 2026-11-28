import { Suspense, lazy } from "react";

import { HapticProvider } from "./components/HapticProvider";
import { ProgressProvider } from "./components/ProgressProvider";
import { Loading, Shell } from "./components/Shell";
import { SoundProvider } from "./components/SoundProvider";
import { ToastProvider } from "./components/ToastFeedback";
import { match, usePath } from "./lib/router";
import { Landing } from "./screens/Landing";

// Every screen but the landing loads on demand, so the first page stays light (DESIGN.md §6).
const AccountScreen = lazy(() => import("./screens/Analytics").then((m) => ({ default: m.AccountScreen })));
const SessionAnalyticsScreen = lazy(() =>
  import("./screens/Analytics").then((m) => ({ default: m.SessionAnalyticsScreen })),
);
const DevComponents = lazy(() => import("./screens/DevComponents").then((m) => ({ default: m.DevComponents })));
const EnsembleScreen = lazy(() => import("./screens/Ensemble").then((m) => ({ default: m.EnsembleScreen })));
const PreviewScreen = lazy(() => import("./screens/Preview").then((m) => ({ default: m.PreviewScreen })));
const PropScreen = lazy(() => import("./screens/PropCheck").then((m) => ({ default: m.PropScreen })));
const ReportScreen = lazy(() => import("./screens/Report").then((m) => ({ default: m.ReportScreen })));
const RevealScreen = lazy(() => import("./screens/Reveal").then((m) => ({ default: m.RevealScreen })));
const SessionsScreen = lazy(() => import("./components/SessionList").then((m) => ({ default: m.SessionsScreen })));
const SimStartScreen = lazy(() => import("./screens/Terminal").then((m) => ({ default: m.SimStartScreen })));
const TerminalScreen = lazy(() => import("./screens/Terminal").then((m) => ({ default: m.TerminalScreen })));
const UploadScreen = lazy(() => import("./screens/Upload").then((m) => ({ default: m.UploadScreen })));

function Routes() {
  const path = usePath();
  let p: Record<string, string> | null;
  if (path === "/upload") return <UploadScreen />;
  if ((p = match("/s/:id/preview", path))) return <PreviewScreen id={p.id as string} />;
  if ((p = match("/s/:id/reveal", path))) return <RevealScreen id={p.id as string} />;
  if ((p = match("/s/:id/report", path))) return <ReportScreen id={p.id as string} />;
  if ((p = match("/s/:id/prop", path))) return <PropScreen id={p.id as string} />;
  if ((p = match("/s/:id/analytics", path))) return <SessionAnalyticsScreen id={p.id as string} />;
  if ((p = match("/accounts/:id", path))) return <AccountScreen id={p.id as string} />;
  if (path === "/ensemble") return <EnsembleScreen />;
  if (path === "/sessions") return <SessionsScreen />;
  if (path === "/sim") return <SimStartScreen />;
  if ((p = match("/sim/:id", path))) return <TerminalScreen id={p.id as string} />;
  if (path === "/dev/components") return <DevComponents />;
  return (
    <div>
      <h1 className="text-2xl font-medium">Page not found</h1>
      <p className="mt-2 text-ink-dim">That address does not exist here.</p>
    </div>
  );
}

export default function App() {
  const path = usePath();
  const landing = path === "/" || path === "";
  return (
    <SoundProvider>
      <ProgressProvider>
        <HapticProvider>
          <ToastProvider>
            {landing ? (
              <Landing />
            ) : (
              <Shell>
                <Suspense fallback={<Loading what="the page" />}>
                  <Routes />
                </Suspense>
              </Shell>
            )}
          </ToastProvider>
        </HapticProvider>
      </ProgressProvider>
    </SoundProvider>
  );
}
