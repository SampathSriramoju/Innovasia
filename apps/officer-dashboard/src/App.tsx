import React, { useState, useEffect } from 'react';
import { api } from './services/api';
import { OfficerUser } from './types';
import { Navbar } from './components/Navbar';
import { OfficerDashboard } from './pages/OfficerDashboard';
import { OfficerLogin } from './pages/OfficerLogin';
import { MultiOfficerDirectoryModal } from './components/MultiOfficerDirectoryModal';

export const App: React.FC = () => {
  const [user, setUser] = useState<OfficerUser | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [isDirectoryOpen, setIsDirectoryOpen] = useState(false);

  useEffect(() => {
    api.validateSession()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setInitialized(true));

    const handleAuthExpired = () => {
      api.clearToken();
      setUser(null);
    };

    window.addEventListener('auth:expired', handleAuthExpired);
    return () => {
      window.removeEventListener('auth:expired', handleAuthExpired);
    };
  }, []);

  const handleLogout = () => {
    api.clearToken();
    setUser(null);
  };

  const handleLoginSuccess = () => {
    const u = api.getUser();
    setUser(u);
  };

  if (!initialized) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center text-white font-sans">
        <div className="flex items-center space-x-3 text-emerald-400">
          <div className="w-5 h-5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-sm font-medium">Loading Officer Portal...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <OfficerLogin onLoginSuccess={handleLoginSuccess} />;
  }

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col font-sans text-slate-900">
      <Navbar 
        user={user} 
        onLogout={handleLogout} 
        onOpenDirectory={() => setIsDirectoryOpen(true)}
      />

      <main className="flex-1 overflow-y-auto p-4 sm:p-6 max-w-7xl w-full mx-auto">
        <OfficerDashboard />
      </main>

      <footer className="bg-white border-t border-slate-200 py-3 px-6 text-center text-xs text-slate-500">
        BOL KISAN © 2026 • Agricultural Extension Officer Operations Portal • Government of Telangana
      </footer>

      {/* Multi-Officer Directory Modal triggered globally from Navbar */}
      <MultiOfficerDirectoryModal
        isOpen={isDirectoryOpen}
        onClose={() => setIsDirectoryOpen(false)}
        currentOfficerId={user?.id}
      />
    </div>
  );
};

export default App;
