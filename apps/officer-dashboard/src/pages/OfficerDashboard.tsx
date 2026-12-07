import React, { useState, useEffect, useMemo } from 'react';
import { api } from '../services/api';
import { TicketSummary, TicketDetail, OfficerAvailabilityStatus } from '../types';
import { SEED_TICKETS } from '../data/seedTickets';
import { TicketCard } from '../components/TicketCard';
import { TicketDetailModal } from '../components/TicketDetailModal';
import { MultiOfficerDirectoryModal } from '../components/MultiOfficerDirectoryModal';
import { 
  AlertTriangle, 
  CheckCircle, 
  Clock, 
  RefreshCw, 
  Filter, 
  Search, 
  X, 
  Sprout, 
  RotateCcw,
  Users,
  ShieldCheck,
  UserCheck,
  Layers
} from 'lucide-react';

interface OfficerDashboardProps {
  initialOfficerStatus?: OfficerAvailabilityStatus;
  onStatusChange?: (status: OfficerAvailabilityStatus) => void;
  onOpenDirectory?: () => void;
  onMessageFarmer?: (farmerId: string, ticketId?: string | null) => void;
}

export const OfficerDashboard: React.FC<OfficerDashboardProps> = ({ onMessageFarmer }) => {
  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState<string>('all'); // 'all', 'open', 'resolved', 'urgent'
  const [selectedTicketDetail, setSelectedTicketDetail] = useState<TicketDetail | null>(null);
  const [selectedMandal, setSelectedMandal] = useState<string>('all');
  const [selectedCrop, setSelectedCrop] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');
  
  // Workload Scope: 'my' (My Assigned Tickets) vs 'district' (All District Tickets - Supervisory View)
  const [workloadScope, setWorkloadScope] = useState<'my' | 'district'>('my');
  
  // Multi-Officer Directory Modal State
  const [isDirectoryModalOpen, setIsDirectoryModalOpen] = useState<boolean>(false);

  // Officer Duty Availability Status
  const [officerStatus, setOfficerStatus] = useState<OfficerAvailabilityStatus>(
    (sessionStorage.getItem('bolkisan_officer_status') as OfficerAvailabilityStatus) || 'AVAILABLE'
  );
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false);
  const [statusNotification, setStatusNotification] = useState<string | null>(null);

  const currentUser = api.getUser();

  const loadTickets = async () => {
    setLoading(true);
    try {
      const data = await api.getTickets();
      if (Array.isArray(data) && data.length > 0) {
        setTickets(data);
      } else {
        // Fallback to high-fidelity seed tickets
        const mappedSeeds: TicketSummary[] = SEED_TICKETS.map(st => ({
          id: st.id,
          ticket_number: st.ticket_number,
          farmer_id: st.farmer.id,
          farmer_name: st.farmer.name,
          farmer_phone: st.farmer.phone,
          state: st.farmer.state,
          district: st.farmer.district,
          mandal: st.farmer.mandal,
          village: st.farmer.village,
          farmer_latitude: st.farmer_latitude || st.exif_verification?.latitude || 17.9689,
          farmer_longitude: st.farmer_longitude || st.exif_verification?.longitude || 79.5941,
          farmer_village: st.farmer.village,
          farmer_district: st.farmer.district,
          assigned_distance_km: st.assigned_distance_km || 8.4,
          assigned_officer_name: st.assigned_officer_name || 'Dr. K. Srinivas Rao (MAO)',
          assigned_officer_id: st.assigned_officer_id || 'usr-officer-01',
          status: (st.status as any) || 'open',
          priority: (st.priority as any) || 'high',
          escalation_reason: st.escalation_reason,
          original_question_transcript: st.original_question_transcript,
          crop_name: st.crop_name,
          target_pest: st.target_pest_or_disease,
          photo_url: st.photo_url || st.attached_image_urls?.[0],
          attached_image_urls: st.attached_image_urls,
          audio_recording_url: st.audio_recording_url,
          has_photo: Boolean(st.photo_url || st.attached_image_urls?.length),
          has_audio: Boolean(st.audio_recording_url),
          created_at: st.created_at,
          resolved_at: st.resolved_at
        }));
        setTickets(mappedSeeds);
      }
    } catch (err) {
      console.warn('Error fetching tickets from backend API, utilizing local seed records:', err);
      const mappedSeeds: TicketSummary[] = SEED_TICKETS.map(st => ({
        id: st.id,
        ticket_number: st.ticket_number,
        farmer_id: st.farmer.id,
        farmer_name: st.farmer.name,
        farmer_phone: st.farmer.phone,
        state: st.farmer.state,
        district: st.farmer.district,
        mandal: st.farmer.mandal,
        village: st.farmer.village,
        farmer_latitude: st.farmer_latitude || st.exif_verification?.latitude || 17.9689,
        farmer_longitude: st.farmer_longitude || st.exif_verification?.longitude || 79.5941,
        farmer_village: st.farmer.village,
        farmer_district: st.farmer.district,
        assigned_distance_km: st.assigned_distance_km || 8.4,
        assigned_officer_name: st.assigned_officer_name || 'Dr. K. Srinivas Rao (MAO)',
        assigned_officer_id: st.assigned_officer_id || 'usr-officer-01',
        status: (st.status as any) || 'open',
        priority: (st.priority as any) || 'high',
        escalation_reason: st.escalation_reason,
        original_question_transcript: st.original_question_transcript,
        crop_name: st.crop_name,
        target_pest: st.target_pest_or_disease,
        photo_url: st.photo_url || st.attached_image_urls?.[0],
        attached_image_urls: st.attached_image_urls,
        audio_recording_url: st.audio_recording_url,
        has_photo: Boolean(st.photo_url || st.attached_image_urls?.length),
        has_audio: Boolean(st.audio_recording_url),
        created_at: st.created_at,
        resolved_at: st.resolved_at
      }));
      setTickets(mappedSeeds);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTickets();
  }, []);

  const handleSelectTicket = async (summary: TicketSummary) => {
    try {
      const detail = await api.getTicketDetail(summary.id);
      setSelectedTicketDetail(detail);
    } catch (err) {
      console.warn('Backend ticket detail fetch failed, fallback to local match:', err);
      const localSeed = SEED_TICKETS.find(s => s.id === summary.id || s.ticket_number === summary.ticket_number);
      if (localSeed) {
        setSelectedTicketDetail(localSeed);
      } else {
        alert('Error loading ticket detail: ' + (err as Error).message);
      }
    }
  };

  const handleResolve = async (prescription: string, metadata?: any) => {
    if (!selectedTicketDetail) return;
    await api.resolveTicket(selectedTicketDetail.id, prescription, metadata);
    await loadTickets();
  };

  // Officer Duty Status Toggle Handler
  const handleToggleOfficerStatus = async (newStatus: OfficerAvailabilityStatus) => {
    setOfficerStatus(newStatus);
    setIsUpdatingStatus(true);
    try {
      await api.updateOfficerStatus(newStatus, 17.9892, 79.6450);
      const msg = newStatus === 'AVAILABLE'
        ? 'Status: AVAILABLE. Automatic assignment is active.'
        : newStatus === 'BUSY'
        ? 'Status: BUSY. Automatic assignment paused for field inspection.'
        : 'Status: OFFLINE. Officer is off duty.';
      setStatusNotification(msg);
      setTimeout(() => setStatusNotification(null), 4000);
    } catch (err) {
      console.warn('Backend status update error:', err);
    } finally {
      setIsUpdatingStatus(false);
    }
  };

  // Metrics calculation
  const isTicketOpen = (t: TicketSummary) => {
    const s = (t.status || '').toLowerCase();
    return s !== 'resolved' && s !== 'closed';
  };
  const isTicketResolved = (t: TicketSummary) => {
    const s = (t.status || '').toLowerCase();
    return s === 'resolved' || s === 'closed';
  };
  const isTicketUrgent = (t: TicketSummary) => {
    const p = (t.priority || '').toLowerCase();
    return p === 'high' || p === 'emergency';
  };

  // Check if a ticket belongs to current officer's jurisdiction / assignment
  const isAssignedToOfficer = (t: TicketSummary) => {
    if (!currentUser) return true;
    const userMandals = (currentUser.assigned_mandals || []).map(m => m.toLowerCase());
    const ticketMandal = (t.mandal || '').toLowerCase();
    
    // Direct officer ID match or assigned officer name match
    if (t.assigned_officer_id && t.assigned_officer_id === currentUser.id) return true;
    if (t.assigned_officer_name && currentUser.name && t.assigned_officer_name.includes(currentUser.name)) return true;
    
    // Mandal jurisdiction match
    if (userMandals.length > 0 && userMandals.includes(ticketMandal)) return true;

    // Fallback default jurisdiction for seed tickets
    return ticketMandal === 'geesugonda' || ticketMandal === 'wardhannapet';
  };

  // Counts for workload scope
  const myAssignedTicketsCount = useMemo(() => {
    return tickets.filter(isAssignedToOfficer).length;
  }, [tickets, currentUser]);

  const allDistrictTicketsCount = tickets.length;

  // Active tickets according to workload scope
  const scopedTickets = useMemo(() => {
    if (workloadScope === 'my') {
      return tickets.filter(isAssignedToOfficer);
    }
    return tickets;
  }, [tickets, workloadScope, currentUser]);

  const totalCount = scopedTickets.length;
  const urgentCount = scopedTickets.filter(isTicketUrgent).length;
  const openCount = scopedTickets.filter(isTicketOpen).length;
  const resolvedCount = scopedTickets.filter(isTicketResolved).length;

  // Dynamically extract unique mandals and crops present in the tickets and officer profile
  const availableMandals = useMemo(() => {
    const set = new Set<string>();
    const userMandals = currentUser?.assigned_mandals || [];
    userMandals.forEach(m => set.add(m));
    tickets.forEach(t => {
      if (t.mandal && t.mandal.trim()) set.add(t.mandal.trim());
    });
    ['Geesugonda', 'Wardhannapet', 'Atmakur', 'Dharmasagar', 'Narsampet'].forEach(m => set.add(m));
    return Array.from(set).sort();
  }, [tickets, currentUser]);

  const availableCrops = useMemo(() => {
    const set = new Set<string>();
    tickets.forEach(t => {
      if (t.crop_name && t.crop_name.trim()) set.add(t.crop_name.trim());
    });
    ['Cotton', 'Chilli', 'Rice', 'Tomato', 'Maize'].forEach(c => set.add(c));
    return Array.from(set).sort();
  }, [tickets]);

  // Client-side multi-parameter filter
  const filteredTickets = useMemo(() => {
    return scopedTickets.filter(t => {
      // 1. Status / Priority filter
      if (filterStatus === 'open' && !isTicketOpen(t)) return false;
      if (filterStatus === 'resolved' && !isTicketResolved(t)) return false;
      if (filterStatus === 'urgent' && !isTicketUrgent(t)) return false;

      // 2. Mandal filter
      if (selectedMandal !== 'all' && (t.mandal || '').toLowerCase() !== selectedMandal.toLowerCase()) {
        return false;
      }

      // 3. Crop filter
      if (selectedCrop !== 'all') {
        const crop = (t.crop_name || '').toLowerCase();
        if (!crop.includes(selectedCrop.toLowerCase())) return false;
      }

      // 4. Search query matching
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        const farmerName = (t.farmer_name || '').toLowerCase();
        const farmerPhone = (t.farmer_phone || '').toLowerCase();
        const ticketNum = (t.ticket_number || '').toLowerCase();
        const crop = (t.crop_name || '').toLowerCase();
        const mandal = (t.mandal || '').toLowerCase();
        const village = (t.village || '').toLowerCase();
        const issue = (t.original_question_transcript || t.escalation_reason || '').toLowerCase();
        const assignedName = (t.assigned_officer_name || '').toLowerCase();

        const matches = farmerName.includes(q) ||
          farmerPhone.includes(q) ||
          ticketNum.includes(q) ||
          crop.includes(q) ||
          mandal.includes(q) ||
          village.includes(q) ||
          issue.includes(q) ||
          assignedName.includes(q);

        if (!matches) return false;
      }

      return true;
    });
  }, [scopedTickets, filterStatus, selectedMandal, selectedCrop, searchQuery]);

  const hasActiveFilters = filterStatus !== 'all' || selectedMandal !== 'all' || selectedCrop !== 'all' || searchQuery.trim() !== '' || workloadScope !== 'my';

  const handleResetFilters = () => {
    setFilterStatus('all');
    setSelectedMandal('all');
    setSelectedCrop('all');
    setSearchQuery('');
    setWorkloadScope('my');
  };

  const statusConfigs: Record<OfficerAvailabilityStatus, { label: string; badgeCls: string; dotCls: string }> = {
    AVAILABLE: {
      label: 'AVAILABLE',
      badgeCls: 'bg-emerald-50 text-emerald-800 border-emerald-300 ring-2 ring-emerald-500/20',
      dotCls: 'bg-emerald-500 animate-pulse'
    },
    BUSY: {
      label: 'BUSY',
      badgeCls: 'bg-amber-50 text-amber-800 border-amber-300 ring-2 ring-amber-500/20',
      dotCls: 'bg-amber-500'
    },
    OFFLINE: {
      label: 'OFFLINE',
      badgeCls: 'bg-slate-100 text-slate-700 border-slate-300 ring-2 ring-slate-400/20',
      dotCls: 'bg-slate-400'
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6">
      {/* Officer Duty Status & Multi-Officer Quick Header Bar */}
      <div className="bg-white rounded-3xl p-4 sm:p-5 shadow-sm border border-slate-200 flex flex-col md:flex-row md:items-center justify-between gap-4">
        {/* Officer Overview */}
        <div className="flex items-center space-x-3.5">
          <div className="p-3 bg-forest-100 text-forest-800 rounded-2xl shadow-xs">
            <ShieldCheck className="w-6 h-6 text-forest-700" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h2 className="text-base sm:text-lg font-bold text-slate-900 font-serif">
                {currentUser?.name || 'Dr. K. Srinivas Rao'}
              </h2>
              <span className="text-[10px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded-md font-mono font-bold border border-slate-200">
                {currentUser?.officer_code || 'AGRI-TS-WGL-042'}
              </span>
            </div>
            <p className="text-xs text-forest-800 font-medium flex items-center space-x-1 mt-0.5">
              <span>{currentUser?.designation || 'Mandal Agriculture Officer (MAO)'}</span>
              <span>•</span>
              <span className="text-slate-500">{currentUser?.assigned_district || 'Warangal'} District</span>
            </p>
          </div>
        </div>

        {/* Status Toggle & Directory Button Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Officer Availability Status Toggle */}
          <div className="flex items-center space-x-1.5 bg-slate-50 p-1.5 rounded-2xl border border-slate-200">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider px-2 hidden sm:inline">
              Duty Status:
            </span>

            {(['AVAILABLE', 'BUSY', 'OFFLINE'] as OfficerAvailabilityStatus[]).map((st) => {
              const isActive = officerStatus === st;
              const cfg = statusConfigs[st];
              return (
                <button
                  key={st}
                  type="button"
                  disabled={isUpdatingStatus}
                  onClick={() => handleToggleOfficerStatus(st)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-black transition-all flex items-center space-x-1.5 cursor-pointer ${
                    isActive
                      ? cfg.badgeCls + ' shadow-xs'
                      : 'text-slate-500 hover:text-slate-900 hover:bg-slate-200/60'
                  }`}
                  title={`Set status to ${st} for automated escalation routing`}
                >
                  <span className={`w-2 h-2 rounded-full ${isActive ? cfg.dotCls : 'bg-slate-300'}`} />
                  <span>{st}</span>
                </button>
              );
            })}
          </div>

          {/* Multi-Officer Directory Button */}
          <button
            type="button"
            onClick={() => setIsDirectoryModalOpen(true)}
            className="flex items-center space-x-2 px-4 py-2 rounded-2xl bg-forest-700 hover:bg-forest-800 text-white font-bold text-xs transition-all shadow-sm active:scale-95 cursor-pointer"
          >
            <Users className="w-4 h-4 text-emerald-300" />
            <span>Multi-Officer Directory</span>
            <span className="bg-forest-900 text-emerald-300 text-[10px] px-1.5 py-0.2 rounded-full font-mono">
              5
            </span>
          </button>
        </div>
      </div>

      {/* Dynamic Status Notification Toast */}
      {statusNotification && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-900 px-4 py-2.5 rounded-2xl text-xs font-semibold flex items-center justify-between shadow-xs animate-in fade-in duration-200">
          <div className="flex items-center space-x-2">
            <CheckCircle className="w-4 h-4 text-emerald-600 flex-shrink-0" />
            <span>{statusNotification}</span>
          </div>
          <button onClick={() => setStatusNotification(null)} className="text-emerald-700 hover:text-emerald-900 font-bold">
            ×
          </button>
        </div>
      )}

      {/* Top Metrics Overview (Clickable to Filter) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Card 1: Total Escalations */}
        <button
          type="button"
          onClick={() => setFilterStatus('all')}
          className={`p-5 rounded-2xl shadow-sm border text-left transition-all cursor-pointer ${
            filterStatus === 'all'
              ? 'bg-white border-forest-600 ring-2 ring-forest-600/30 shadow-md'
              : 'bg-white border-slate-200 hover:border-slate-300 hover:shadow'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-slate-500">
              {workloadScope === 'my' ? 'My Assigned Escalations' : 'District Total Escalations'}
            </span>
            <div className={`p-2 rounded-xl ${filterStatus === 'all' ? 'bg-forest-100 text-forest-700' : 'bg-slate-100 text-slate-600'}`}>
              <Clock className="w-5 h-5" />
            </div>
          </div>
          <p className="text-2xl font-black text-slate-900 mt-2">{totalCount}</p>
          <span className="text-xs text-slate-400">
            {workloadScope === 'my' ? 'In your assigned jurisdiction' : 'Supervisory district queue count'}
          </span>
        </button>

        {/* Card 2: Urgent Safety Risks */}
        <button
          type="button"
          onClick={() => setFilterStatus('urgent')}
          className={`p-5 rounded-2xl shadow-sm border text-left transition-all cursor-pointer ${
            filterStatus === 'urgent'
              ? 'bg-red-50/80 border-red-600 ring-2 ring-red-600/30 shadow-md'
              : 'bg-white border-red-200 bg-red-50/20 hover:border-red-400 hover:shadow'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-red-600">Urgent Safety Risks</span>
            <div className="p-2 bg-red-100 rounded-xl text-red-600">
              <AlertTriangle className="w-5 h-5" />
            </div>
          </div>
          <p className="text-2xl font-black text-red-700 mt-2">{urgentCount}</p>
          <span className="text-xs text-red-600 font-medium">Pesticide & Quarantine Alerts</span>
        </button>

        {/* Card 3: Awaiting Review */}
        <button
          type="button"
          onClick={() => setFilterStatus('open')}
          className={`p-5 rounded-2xl shadow-sm border text-left transition-all cursor-pointer ${
            filterStatus === 'open'
              ? 'bg-amber-50/80 border-amber-600 ring-2 ring-amber-600/30 shadow-md'
              : 'bg-white border-amber-200 hover:border-amber-400 hover:shadow'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-amber-600">Awaiting Review</span>
            <div className="p-2 bg-amber-100 rounded-xl text-amber-600">
              <Clock className="w-5 h-5" />
            </div>
          </div>
          <p className="text-2xl font-black text-amber-700 mt-2">{openCount}</p>
          <span className="text-xs text-slate-400">Needs officer prescription</span>
        </button>

        {/* Card 4: Resolved Cases */}
        <button
          type="button"
          onClick={() => setFilterStatus('resolved')}
          className={`p-5 rounded-2xl shadow-sm border text-left transition-all cursor-pointer ${
            filterStatus === 'resolved'
              ? 'bg-emerald-50/80 border-emerald-600 ring-2 ring-emerald-600/30 shadow-md'
              : 'bg-white border-green-200 hover:border-green-400 hover:shadow'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase text-green-600">Resolved Cases</span>
            <div className="p-2 bg-green-100 rounded-xl text-green-600">
              <CheckCircle className="w-5 h-5" />
            </div>
          </div>
          <p className="text-2xl font-black text-green-700 mt-2">{resolvedCount}</p>
          <span className="text-xs text-slate-400">Voice feedback dispatched</span>
        </button>
      </div>

      {/* Workload Scope Selector Bar (My Assigned Tickets vs All District Tickets) */}
      <div className="bg-white p-2 rounded-2xl shadow-sm border border-slate-200 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center space-x-2 p-1 bg-slate-100 rounded-xl">
          <button
            type="button"
            onClick={() => setWorkloadScope('my')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer ${
              workloadScope === 'my'
                ? 'bg-forest-700 text-white shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/60'
            }`}
          >
            <UserCheck className="w-4 h-4" />
            <span>My Assigned Tickets</span>
            <span className={`text-[10px] px-1.5 py-0.2 rounded-full font-mono ${workloadScope === 'my' ? 'bg-forest-900 text-emerald-300' : 'bg-slate-200 text-slate-700'}`}>
              {myAssignedTicketsCount}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setWorkloadScope('district')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer ${
              workloadScope === 'district'
                ? 'bg-forest-700 text-white shadow-xs'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/60'
            }`}
          >
            <Layers className="w-4 h-4" />
            <span>All District Tickets (Supervisory View)</span>
            <span className={`text-[10px] px-1.5 py-0.2 rounded-full font-mono ${workloadScope === 'district' ? 'bg-forest-900 text-emerald-300' : 'bg-slate-200 text-slate-700'}`}>
              {allDistrictTicketsCount}
            </span>
          </button>
        </div>

        <div className="px-3 text-xs text-slate-500 font-medium hidden md:block">
          {workloadScope === 'my'
            ? 'Showing escalations assigned to your Rythu Vedika jurisdiction.'
            : 'Supervisory overview across all mandals in the district.'}
        </div>
      </div>

      {/* Search and Advanced Filter Bar */}
      <div className="bg-white p-4 rounded-2xl shadow-sm border border-slate-200 space-y-3">
        {/* Search Input Bar */}
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by farmer name, mobile number, ticket ID (e.g. BK-2026-...), crop, village, or officer..."
            className="w-full pl-10 pr-10 py-2 border border-slate-200 rounded-xl text-xs sm:text-sm placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-forest-600 focus:border-forest-600 bg-slate-50/50"
          />
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600 p-0.5 rounded-full"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Filter Pills & Selects */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1 border-t border-slate-100">
          {/* Status Pills */}
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <button
              onClick={() => setFilterStatus('all')}
              className={`px-3 sm:px-4 py-1.5 rounded-xl text-xs font-bold transition-all ${
                filterStatus === 'all'
                  ? 'bg-forest-700 text-white shadow-sm'
                  : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
              }`}
            >
              All ({totalCount})
            </button>
            <button
              onClick={() => setFilterStatus('urgent')}
              className={`px-3 sm:px-4 py-1.5 rounded-xl text-xs font-bold transition-all ${
                filterStatus === 'urgent'
                  ? 'bg-red-600 text-white shadow-sm'
                  : 'bg-red-50 text-red-700 hover:bg-red-100'
              }`}
            >
              Urgent Risks ({urgentCount})
            </button>
            <button
              onClick={() => setFilterStatus('open')}
              className={`px-3 sm:px-4 py-1.5 rounded-xl text-xs font-bold transition-all ${
                filterStatus === 'open'
                  ? 'bg-amber-600 text-white shadow-sm'
                  : 'bg-amber-50 text-amber-700 hover:bg-amber-100'
              }`}
            >
              Open ({openCount})
            </button>
            <button
              onClick={() => setFilterStatus('resolved')}
              className={`px-3 sm:px-4 py-1.5 rounded-xl text-xs font-bold transition-all ${
                filterStatus === 'resolved'
                  ? 'bg-forest-700 text-white shadow-sm'
                  : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
              }`}
            >
              Resolved ({resolvedCount})
            </button>
          </div>

          {/* Dropdown Filters (Crop, Mandal) + Actions */}
          <div className="flex flex-wrap items-center gap-2.5">
            {/* Crop Dropdown */}
            <div className="flex items-center space-x-1.5 text-xs text-slate-600">
              <Sprout className="w-3.5 h-3.5 text-forest-600" />
              <span className="font-semibold hidden sm:inline">Crop:</span>
              <select
                value={selectedCrop}
                onChange={(e) => setSelectedCrop(e.target.value)}
                className="border border-slate-300 rounded-xl px-2.5 py-1 text-xs font-medium focus:ring-1 focus:ring-forest-600 bg-white"
              >
                <option value="all">All Crops</option>
                {availableCrops.map(c => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            {/* Mandal Dropdown */}
            <div className="flex items-center space-x-1.5 text-xs text-slate-600">
              <Filter className="w-3.5 h-3.5 text-slate-400" />
              <span className="font-semibold hidden sm:inline">Mandal:</span>
              <select
                value={selectedMandal}
                onChange={(e) => setSelectedMandal(e.target.value)}
                className="border border-slate-300 rounded-xl px-2.5 py-1 text-xs font-medium focus:ring-1 focus:ring-forest-600 bg-white"
              >
                <option value="all">All Mandals</option>
                {availableMandals.map(m => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>

            {/* Reset Filters button if any filter is active */}
            {hasActiveFilters && (
              <button
                onClick={handleResetFilters}
                className="flex items-center space-x-1 text-xs text-slate-600 hover:text-slate-900 border border-slate-200 px-2.5 py-1 rounded-xl hover:bg-slate-100 transition-colors font-medium"
                title="Reset all filters"
              >
                <RotateCcw className="w-3 h-3 text-slate-500" />
                <span>Reset</span>
              </button>
            )}

            {/* Refresh button */}
            <button
              onClick={loadTickets}
              className="flex items-center space-x-1.5 text-xs text-slate-700 hover:text-slate-900 border border-slate-200 px-3 py-1 rounded-xl hover:bg-slate-50 transition-colors font-semibold"
            >
              <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          </div>
        </div>
      </div>

      {/* Ticket List Stream */}
      <div className="space-y-3">
        {loading ? (
          <div className="bg-white rounded-2xl p-12 text-center text-slate-500 space-y-2 border border-slate-200">
            <RefreshCw className="w-6 h-6 animate-spin mx-auto text-forest-700" />
            <p className="text-sm font-medium">Synchronizing Mandal Agricultural Escalations...</p>
          </div>
        ) : filteredTickets.length === 0 ? (
          <div className="bg-white rounded-2xl p-12 text-center text-slate-500 space-y-3 border border-slate-200">
            <CheckCircle className="w-8 h-8 text-forest-600 mx-auto" />
            <p className="text-base font-bold text-slate-800">
              {hasActiveFilters ? 'No Tickets Match Your Filter Criteria' : 'No Escalated Tickets in this Filter'}
            </p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              {hasActiveFilters
                ? 'Try clearing your search query or broadening the Mandal and Crop filters.'
                : 'All farmer inquiries in this scope are currently addressed.'}
            </p>
            {hasActiveFilters && (
              <button
                onClick={handleResetFilters}
                className="inline-flex items-center space-x-1.5 px-4 py-2 bg-forest-700 text-white rounded-xl text-xs font-bold hover:bg-forest-800 transition-all shadow-sm"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Show All Escalations</span>
              </button>
            )}
          </div>
        ) : (
          filteredTickets.map((ticket) => (
            <TicketCard
              key={ticket.id}
              ticket={ticket}
              onSelect={handleSelectTicket}
            />
          ))
        )}
      </div>

      {/* Detail & Prescription Modal with Interactive Map */}
      {selectedTicketDetail && (
        <TicketDetailModal
          ticket={selectedTicketDetail}
          onClose={() => setSelectedTicketDetail(null)}
          onResolve={handleResolve}
          onStatusChange={async () => {
            await loadTickets();
          }}
          onMessageFarmer={onMessageFarmer ? (farmerId, ticketId) => onMessageFarmer(farmerId, ticketId) : undefined}
        />
      )}

      {/* Multi-Officer Directory Modal */}
      <MultiOfficerDirectoryModal
        isOpen={isDirectoryModalOpen}
        onClose={() => setIsDirectoryModalOpen(false)}
        currentOfficerId={currentUser?.id}
        onSelectOfficerFilter={(officerName, mandal) => {
          setWorkloadScope('district');
          if (mandal) setSelectedMandal(mandal);
          setSearchQuery(officerName);
        }}
      />
    </div>
  );
};
