import React, { useState } from 'react';
import { OfficerUser, OfficerAvailabilityStatus } from '../types';
import { api } from '../services/api';
import { 
  ShieldCheck, 
  LogOut, 
  MapPin, 
  Users, 
  ChevronDown, 
  Check,
  MessageSquare,
  ClipboardList
} from 'lucide-react';

interface NavbarProps {
  user: OfficerUser | null;
  onLogout: () => void;
  officerStatus?: OfficerAvailabilityStatus;
  onStatusChange?: (status: OfficerAvailabilityStatus) => void;
  onOpenDirectory?: () => void;
  activeTab?: 'tickets' | 'messages';
  onTabChange?: (tab: 'tickets' | 'messages') => void;
  unreadMessageCount?: number;
}

export const Navbar: React.FC<NavbarProps> = ({ 
  user, 
  onLogout,
  officerStatus = 'AVAILABLE',
  onStatusChange,
  onOpenDirectory,
  activeTab = 'tickets',
  onTabChange,
  unreadMessageCount = 0
}) => {
  const [currentStatus, setCurrentStatus] = useState<OfficerAvailabilityStatus>(
    officerStatus || (sessionStorage.getItem('bolkisan_officer_status') as OfficerAvailabilityStatus) || 'AVAILABLE'
  );
  const [isStatusMenuOpen, setIsStatusMenuOpen] = useState(false);
  const [isUpdating, setIsUpdating] = useState(false);

  const statusConfigs: Record<OfficerAvailabilityStatus, { label: string; sublabel: string; color: string; badgeCls: string; dotCls: string }> = {
    AVAILABLE: {
      label: 'AVAILABLE',
      sublabel: 'Ready for auto-assignment',
      color: 'emerald',
      badgeCls: 'bg-emerald-950/80 text-emerald-300 border-emerald-500/80 hover:bg-emerald-900',
      dotCls: 'bg-emerald-400 animate-pulse'
    },
    BUSY: {
      label: 'BUSY',
      sublabel: 'On field inspection',
      color: 'amber',
      badgeCls: 'bg-amber-950/80 text-amber-300 border-amber-500/80 hover:bg-amber-900',
      dotCls: 'bg-amber-400'
    },
    OFFLINE: {
      label: 'OFFLINE',
      sublabel: 'Off duty / Shift ended',
      color: 'slate',
      badgeCls: 'bg-slate-800 text-slate-300 border-slate-600 hover:bg-slate-700',
      dotCls: 'bg-slate-400'
    }
  };

  const handleSelectStatus = async (newStatus: OfficerAvailabilityStatus) => {
    setIsStatusMenuOpen(false);
    if (newStatus === currentStatus) return;

    setCurrentStatus(newStatus);
    setIsUpdating(true);
    try {
      await api.updateOfficerStatus(newStatus, 17.9892, 79.6450);
      if (onStatusChange) {
        onStatusChange(newStatus);
      }
    } catch (err) {
      console.warn('Status update API error, falling back locally:', err);
    } finally {
      setIsUpdating(false);
    }
  };

  const activeConfig = statusConfigs[currentStatus] || statusConfigs.AVAILABLE;

  return (
    <header className="bg-forest-900 text-white shadow-md border-b border-forest-800 sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
        {/* Brand & Portal Identity */}
        <div className="flex items-center space-x-3 flex-shrink-0">
          <div className="bg-forest-700 p-2 rounded-xl text-emerald-300 shadow-xs">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-base sm:text-lg font-bold tracking-tight text-white font-serif flex items-center space-x-1.5">
              <span>Bol Kisan</span>
              <span className="text-[10px] font-sans font-extrabold uppercase px-1.5 py-0.5 rounded bg-forest-800 text-emerald-300 border border-forest-700">
                Officer Portal
              </span>
            </h1>
            <p className="text-[11px] text-forest-200 hidden sm:block">
              Government of Telangana • Extension Command Console
            </p>
          </div>
        </div>

        {user && (
          <div className="flex items-center space-x-2 sm:space-x-3">
            {/* Primary Navigation Tabs: Tickets vs Messages / Chats */}
            {onTabChange && (
              <div className="flex items-center bg-forest-950/70 p-1 rounded-xl border border-forest-700/80">
                <button
                  type="button"
                  onClick={() => onTabChange('tickets')}
                  className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-lg text-xs font-bold transition-colors ${
                    activeTab === 'tickets'
                      ? 'bg-forest-700 text-white shadow-xs'
                      : 'text-forest-200 hover:text-white'
                  }`}
                >
                  <ClipboardList className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Tickets</span>
                </button>
                <button
                  type="button"
                  onClick={() => onTabChange('messages')}
                  className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-lg text-xs font-bold transition-colors ${
                    activeTab === 'messages'
                      ? 'bg-forest-700 text-white shadow-xs'
                      : 'text-forest-200 hover:text-white'
                  }`}
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Messages</span>
                  {unreadMessageCount > 0 && (
                    <span className="bg-emerald-400 text-forest-950 text-[10px] font-black px-1.5 py-0.2 rounded-full">
                      {unreadMessageCount}
                    </span>
                  )}
                </button>
              </div>
            )}

            {/* Multi-Officer Directory Button */}
            {onOpenDirectory && (
              <button
                type="button"
                onClick={onOpenDirectory}
                className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-forest-800 hover:bg-forest-700 text-emerald-200 border border-forest-700 text-xs font-bold transition-all shadow-2xs cursor-pointer active:scale-95"
                title="View all registered extension officers in district"
              >
                <Users className="w-4 h-4 text-emerald-400" />
                <span className="hidden md:inline">Officers Directory</span>
                <span className="text-[10px] font-mono bg-forest-950 px-1.5 py-0.2 rounded-full text-emerald-300">
                  5
                </span>
              </button>
            )}

            {/* Officer Duty Status Toggle Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setIsStatusMenuOpen(!isStatusMenuOpen)}
                disabled={isUpdating}
                className={`flex items-center space-x-2 px-3 py-1.5 rounded-xl border text-xs font-black transition-all shadow-sm cursor-pointer ${activeConfig.badgeCls}`}
                title="Click to toggle officer availability status for auto-assignment"
              >
                <span className={`w-2 h-2 rounded-full ${activeConfig.dotCls}`} />
                <span className="tracking-wide">{currentStatus}</span>
                <ChevronDown className="w-3.5 h-3.5 opacity-70" />
              </button>

              {/* Status Dropdown Menu */}
              {isStatusMenuOpen && (
                <div className="absolute right-0 mt-1.5 w-56 bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl overflow-hidden z-50 text-xs animate-in fade-in slide-in-from-top-1 duration-150">
                  <div className="px-3 py-2 bg-slate-950 border-b border-slate-800 text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                    Change Duty Availability
                  </div>

                  {(['AVAILABLE', 'BUSY', 'OFFLINE'] as OfficerAvailabilityStatus[]).map((st) => {
                    const cfg = statusConfigs[st];
                    const isSelected = st === currentStatus;

                    return (
                      <button
                        key={st}
                        type="button"
                        onClick={() => handleSelectStatus(st)}
                        className={`w-full text-left px-3.5 py-2.5 flex items-start justify-between transition-colors hover:bg-slate-800 cursor-pointer ${
                          isSelected ? 'bg-slate-800/80 font-bold' : ''
                        }`}
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center space-x-2">
                            <span className={`w-2 h-2 rounded-full ${cfg.dotCls}`} />
                            <span className={st === 'AVAILABLE' ? 'text-emerald-300' : st === 'BUSY' ? 'text-amber-300' : 'text-slate-300'}>
                              {cfg.label}
                            </span>
                          </div>
                          <p className="text-[10px] text-slate-400 pl-4">{cfg.sublabel}</p>
                        </div>

                        {isSelected && (
                          <Check className="w-4 h-4 text-emerald-400 mt-0.5 flex-shrink-0" />
                        )}
                      </button>
                    );
                  })}

                  <div className="p-2 bg-slate-950/70 border-t border-slate-800 text-[10px] text-slate-400">
                    <p className="leading-tight">
                      * Automatic assignment routes new farmer tickets only when set to <strong>AVAILABLE</strong>.
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Officer Designation & Location */}
            <div className="text-right hidden lg:block border-l border-forest-800 pl-3">
              <p className="text-xs font-bold text-white">{user.name || user.designation}</p>
              <div className="flex items-center space-x-1 text-[11px] text-forest-200 justify-end">
                <MapPin className="w-3 h-3 text-harvest-400" />
                <span>{user.assigned_district} ({user.assigned_mandals.slice(0, 2).join(', ')})</span>
              </div>
            </div>

            {/* Logout Button */}
            <button
              onClick={onLogout}
              className="flex items-center space-x-1 bg-forest-800 hover:bg-forest-700 text-forest-100 px-3 py-1.5 rounded-xl text-xs font-semibold transition-colors border border-forest-700 cursor-pointer"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        )}
      </div>
    </header>
  );
};
