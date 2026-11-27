import { HapticProvider } from "./components/HapticProvider";
import { Shell } from "./components/Shell";
import { SoundProvider } from "./components/SoundProvider";
import { ToastProvider } from "./components/ToastFeedback";
import { match, usePath } from "./lib/router";
import { AccountScreen, SessionAnalyticsScreen } from "./screens/Analytics";
import { DevComponents } from "./screens/DevComponents";
import { EnsembleScreen } from "./screens/Ensemble";
import { PreviewScreen } from "./screens/Preview";
import { PropScreen } from "./screens/PropCheck";
import { ReportScreen } from "./screens/Report";
import { RevealScreen } from "./screens/Reveal";
import { SimStartScreen, TerminalScreen } from "./screens/Terminal";
import { UploadScreen } from "./screens/Upload";

function Routes() {
  const path = usePath();
  let p: Record<string, string> | null;
  if (path === "/" || path === "") return <UploadScreen />;
  if ((p = match("/s/:id/preview", path))) return <PreviewScreen id={p.id as string} />;
  if ((p = match("/s/:id/reveal", path))) return <RevealScreen id={p.id as string} />;
  if ((p = match("/s/:id/report", path))) return <ReportScreen id={p.id as string} />;
  if ((p = match("/s/:id/prop", path))) return <PropScreen id={p.id as string} />;
  if ((p = match("/s/:id/analytics", path))) return <SessionAnalyticsScreen id={p.id as string} />;
  if ((p = match("/accounts/:id", path))) return <AccountScreen id={p.id as string} />;
  if (path === "/ensemble") return <EnsembleScreen />;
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
  return (
    <SoundProvider>
      <HapticProvider>
        <ToastProvider>
          <Shell>
            <Routes />
          </Shell>
        </ToastProvider>
      </HapticProvider>
    </SoundProvider>
  );
}
