import React, { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';
import Sidebar from './components/Sidebar';
import TopBar from './components/TopBar';
import ConfirmationModal from './components/ConfirmationModal';
import OverviewPage from './pages/OverviewPage';
import AIWorkspacePage from './pages/AIWorkspacePage';
import TaskManagerPage from './pages/TaskManagerPage';
import ComputerControlPage from './pages/ComputerControlPage';
import BrowserAutomationPage from './pages/BrowserAutomationPage';
import FilesProjectsPage from './pages/FilesProjectsPage';
import DeveloperToolsPage from './pages/DeveloperToolsPage';
import MemoryCenterPage from './pages/MemoryCenterPage';
import BrainPage from './pages/BrainPage';
import StartupIntro from './components/StartupIntro';
import LiveActivityPage from './pages/LiveActivityPage';
import BenchmarkLabPage from './pages/BenchmarkLabPage';
import DevicesPermissionsPage from './pages/DevicesPermissionsPage';
import SettingsPage from './pages/SettingsPage';
import { api } from './services/api';
import { VoiceInputController } from './services/voice';
import AuthPage from './pages/AuthPage';
import AuthPCPage from './pages/AuthPCPage';
import { auth, onAuthStateChanged, signOut } from './services/firebase';

export default function App() {
  const [activePage, setActivePage] = useState('overview');
  const [authUser, setAuthUser] = useState(null);
  const [authReady, setAuthReady] = useState(false);
  const [showIntro, setShowIntro] = useState(true);
  const [health, setHealth] = useState(null);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [notice, setNotice] = useState(null);
  const [pendingConfirm, setPendingConfirm] = useState(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [runningCommand, setRunningCommand] = useState(false);

  // Voice input state (NO speech output!)
  const [listening, setListening] = useState(false);
  const [interimText, setInterimText] = useState('');
  const voiceRef = useRef(null);
  const convRef = useRef(null);
  convRef.current = activeConversationId;

  const notify = (message, kind = 'info') => {
    if (!message) return;
    setNotice({ message, kind });
  };

  const refreshHealth = async () => {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth({ status: 'offline', groq: { configured: false }, companion: { status: 'offline' } });
    }
  };

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, (user) => {
      const isSocial = user?.providerData?.some((p) => p.providerId !== 'password');
      setAuthUser(user && (user.emailVerified || isSocial) ? user : null);
      setAuthReady(true);
    });
    return unsubscribe;
  }, []);

  useEffect(() => {
    const introTimer = window.setTimeout(() => setShowIntro(false), 3600);
    return () => window.clearTimeout(introTimer);
  }, []);

  useEffect(() => {
    const trackClick = (event) => {
      const target = event.target?.closest?.('button, a, [role=button], [data-brain-track]');
      if (!target || target.closest('[data-brain-ignore]')) return;
      const label = (target.getAttribute('aria-label') || target.getAttribute('title') || target.dataset.brainTrack || target.innerText || target.textContent || target.tagName || 'UI control').trim().replace(/\s+/g, ' ').slice(0, 100);
      if (!label) return;
      api.logBrainEvent({ event_type: 'ui_click', label, page: activePage, metadata: { element: target.tagName.toLowerCase(), control: target.getAttribute('type') || '' } }).catch(() => {});
    };
    document.addEventListener('click', trackClick, true);
    return () => document.removeEventListener('click', trackClick, true);
  }, [activePage]);

  useEffect(() => {
    refreshHealth();
    const id = setInterval(refreshHealth, 12000);
    return () => clearInterval(id);
  }, []);

  const handleCommand = async (instruction, source = 'typed') => {
    setRunningCommand(true);
    try {
      const res =
        source === 'voice'
          ? await api.sendVoiceCommand(instruction, convRef.current)
          : await api.sendCommand(instruction, convRef.current, source);

      if (res.data?.conversation_id) setActiveConversationId(res.data.conversation_id);
      if (res.data?.stop_listening) {
        voiceRef.current?.stop();
        notify('Stopped listening.', 'info');
        return;
      }
      if (res.data?.duplicate_ignored) return;
      if (res.status === 'confirmation_required') {
        const pendingAction = res.data?.actions?.find((a) => a.status === 'confirmation_required');
        if (pendingAction?.data) setPendingConfirm(pendingAction.data);
        else if (res.data?.confirmation_id) setPendingConfirm(res.data);
        return;
      }
      if (res.result) {
        notify(res.result, res.success ? 'success' : 'error');
      }
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      setRunningCommand(false);
    }
  };

  const toggleMic = () => {
    if (!voiceRef.current) {
      voiceRef.current = new VoiceInputController({
        onTranscript: (text, isStop) => {
          if (isStop) {
            notify('Stopped listening.', 'info');
            return;
          }
          handleCommand(text, 'voice');
        },
        onInterim: (t) => setInterimText(t),
        onStateChange: (on) => setListening(on),
        onError: (err) => notify(err, 'warning'),
      });
    }
    voiceRef.current.toggle();
  };

  const handleEmergencyToggle = async () => {
    try {
      const isStopped = !!health?.emergency_stop?.stopped;
      const res = isStopped ? await api.emergencyReset() : await api.emergencyStop();
      notify(res.result, isStopped ? 'success' : 'warning');
      refreshHealth();
    } catch (e) {
      notify(e.message, 'error');
    }
  };

  const handleConfirmDecision = async (confirmationId, approved) => {
    setConfirmBusy(true);
    try {
      const res = await api.confirmAction(confirmationId, approved);
      setPendingConfirm(null);
      notify(res.result, res.success ? (approved ? 'success' : 'warning') : 'error');
    } catch (e) {
      notify(e.message, 'error');
    } finally {
      setConfirmBusy(false);
    }
  };

  const renderPage = () => {
    switch (activePage) {
      case 'overview':
        return <OverviewPage health={health} onNavigate={setActivePage} onNotify={notify} />;
      case 'workspace':
        return (
          <AIWorkspacePage
            activeConversationId={activeConversationId}
            onSelectConversation={setActiveConversationId}
            onConfirmation={setPendingConfirm}
            onNotify={notify}
          />
        );
      case 'task-manager':
        return <TaskManagerPage onConfirmation={setPendingConfirm} onNotify={notify} />;
      case 'control':
        return <ComputerControlPage onNotify={notify} />;
      case 'browser':
        return <BrowserAutomationPage onNotify={notify} />;
      case 'files':
        return <FilesProjectsPage onConfirmation={setPendingConfirm} onNotify={notify} />;
      case 'developer':
        return <DeveloperToolsPage onConfirmation={setPendingConfirm} onNotify={notify} />;
      case 'brain':
        return <BrainPage onNotify={notify} />;
      case 'auth-pc':
        return <AuthPCPage onNotify={notify} />;
      case 'memory':
        return <MemoryCenterPage onNotify={notify} />;
      case 'activity':
        return <LiveActivityPage onNotify={notify} />;
      case 'benchmark':
        return <BenchmarkLabPage onNotify={notify} />;
      case 'permissions':
        return (
          <DevicesPermissionsPage
            onConfirmation={setPendingConfirm}
            onNotify={notify}
            onHealthRefresh={refreshHealth}
          />
        );
      case 'settings':
        return <SettingsPage onNotify={notify} onHealthRefresh={refreshHealth} />;
      default:
        return <OverviewPage health={health} onNavigate={setActivePage} onNotify={notify} />;
    }
  };

  if (showIntro) return <StartupIntro />;
  if (!authReady) return <div className="auth-loading"><div className="auth-loading-mark">SH</div><span>Preparing your secure workspace…</span></div>;
  if (!authUser) return <AuthPage onAuthenticated={setAuthUser} />;

  return (
    <>
    <div className={`app-shell ${showIntro ? 'app-enter-pending' : 'app-entered'}`}>
      <Sidebar activePage={activePage} onSelect={setActivePage} health={health} onSignOut={() => signOut(auth)} user={authUser} />
      <div className="main-area">
        <TopBar
          health={health}
          listening={listening}
          interimText={interimText}
          onToggleMic={toggleMic}
          onRunCommand={handleCommand}
          runningCommand={runningCommand}
          onEmergencyToggle={handleEmergencyToggle}
        />
        <main className="page-content">
          {notice && (
            <div
              className={`banner ${notice.kind === 'error' ? 'error' : notice.kind === 'warning' ? 'warning' : notice.kind === 'success' ? 'success' : ''}`}
              style={{ marginBottom: 16 }}
            >
              <span>{notice.message}</span>
              <button
                type="button"
                className="btn btn-sm"
                style={{ padding: 3, border: 'none', background: 'transparent' }}
                onClick={() => setNotice(null)}
                aria-label="Dismiss message"
              >
                <X size={14} />
              </button>
            </div>
          )}
          {renderPage()}
        </main>
      </div>
      <ConfirmationModal pending={pendingConfirm} onDecision={handleConfirmDecision} busy={confirmBusy} />
    </div>
    </>
  );
}
