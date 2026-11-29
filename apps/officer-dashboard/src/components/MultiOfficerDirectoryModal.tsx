import React, { useState, useEffect, useMemo } from 'react';
import { OfficerDirectoryItem, OfficerAvailabilityStatus } from '../types';
import { api } from '../services/api';
import {
  X,
  Users,
  Search,
  Phone,
  Mail,
  Building2,
  CheckCircle2,
  Clock,
  RefreshCw,
  ChevronRight
} from 'lucide-react';

interface MultiOfficerDirectoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentOfficerId?: string;
  onSelectOfficerFilter?: (officerName: string, mandal?: string) => void;
}

export const MultiOfficerDirectoryModal: React.FC<MultiOfficerDirectoryModalProps> = ({
  isOpen,
  onClose,
  currentOfficerId,
  onSelectOfficerFilter
}) => {
  const [officers, setOfficers] = useState<OfficerDirectoryItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<'ALL' | OfficerAvailabilityStatus>('ALL');
  const [roleFilter, setRoleFilter] = useState<string>('ALL');

  const loadDirectory = async () => {
    setLoading(true);
    try {
      const data = await api.fetchOfficersDirectory();
      setOfficers(data);
    } catch (err) {
      console.error('Failed to load officers directory:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      loadDirectory();
    }
  }, [isOpen]);

  const filteredOfficers = useMemo(() => {
    return officers.filter((off) => {
      // 1. Status Filter
      if (statusFilter !== 'ALL' && off.availability_status !== statusFilter) {
        return false;
      }

      // 2. Role Filter
      if (roleFilter !== 'ALL') {
        const des = (off.designation || '').toUpperCase();
        if (!des.includes(roleFilter.toUpperCase())) {
          return false;
        }
      }

      // 3. Search query
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        const name = (off.name || '').toLowerCase();
        const code = (off.officer_code || '').toLowerCase();
        const phone = (off.phone_number || '').toLowerCase();
        const district = (off.district || '').toLowerCase();
        const mandals = (off.mandals || []).join(' ').toLowerCase();
        const address = (off.office_address || '').toLowerCase();

        return (
          name.includes(q) ||
          code.includes(q) ||
          phone.includes(q) ||
          district.includes(q) ||
          mandals.includes(q) ||
          address.includes(q)
        );
      }

      return true;
    });
  }, [officers, statusFilter, roleFilter, searchQuery]);

  // Aggregate metrics
  const totalOfficers = officers.length;
  const availableCount = officers.filter(o => o.availability_status === 'AVAILABLE').length;
  const busyCount = officers.filter(o => o.availability_status === 'BUSY').length;
  const offlineCount = officers.filter(o => o.availability_status === 'OFFLINE').length;
  const totalActiveWorkload = officers.reduce((sum, o) => sum + (o.active_tickets_count || 0), 0);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-sm flex items-center justify-center p-2 sm:p-4 overflow-y-auto">
      <div className="bg-white rounded-3xl max-w-5xl w-full shadow-2xl border border-slate-200 overflow-hidden my-4 sm:my-8 flex flex-col max-h-[92vh]">
        {/* Modal Header */}
        <div className="bg-slate-900 text-white px-6 py-4 flex items-center justify-between border-b border-slate-800 flex-shrink-0">
          <div className="flex items-center space-x-3">
            <div className="p-2.5 bg-forest-800 text-emerald-400 rounded-2xl shadow-sm">
              <Users className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="text-base sm:text-lg font-bold font-serif">
                  Multi-Officer Directory & Real-Time Availability
                </h2>
                <span className="text-[10px] font-mono bg-forest-900 text-emerald-300 border border-forest-700 px-2.5 py-0.5 rounded-full font-bold">
                  Warangal Agri District
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Extension Officer Roster • Rythu Vedika Base Locations & Active Escalation Workloads
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            <button
              type="button"
              onClick={loadDirectory}
              title="Refresh roster"
              className="p-2 text-slate-400 hover:text-white rounded-xl hover:bg-slate-800 transition-colors"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 text-slate-400 hover:text-white rounded-xl hover:bg-slate-800 transition-colors"
            >
              <X className="w-6 h-6" />
            </button>
          </div>
        </div>

        {/* Aggregate KPI Ribbon */}
        <div className="bg-slate-50 border-b border-slate-200 p-4 sm:px-6 grid grid-cols-2 sm:grid-cols-5 gap-3 flex-shrink-0">
          <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
            <span className="text-[10px] uppercase font-bold text-slate-400 block">Total Officers</span>
            <p className="text-xl font-black text-slate-900 mt-0.5">{totalOfficers}</p>
            <span className="text-[10px] text-slate-500 font-medium">District Roster</span>
          </div>

          <div className="bg-white p-3 rounded-xl border border-emerald-200 shadow-2xs">
            <div className="flex items-center space-x-1.5">
              <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
              <span className="text-[10px] uppercase font-bold text-emerald-700">Available</span>
            </div>
            <p className="text-xl font-black text-emerald-700 mt-0.5">{availableCount}</p>
            <span className="text-[10px] text-emerald-600 font-medium">Ready for Dispatch</span>
          </div>

          <div className="bg-white p-3 rounded-xl border border-amber-200 shadow-2xs">
            <div className="flex items-center space-x-1.5">
              <span className="w-2 h-2 rounded-full bg-amber-500" />
              <span className="text-[10px] uppercase font-bold text-amber-700">Busy / In Field</span>
            </div>
            <p className="text-xl font-black text-amber-700 mt-0.5">{busyCount}</p>
            <span className="text-[10px] text-amber-600 font-medium">Field Inspection</span>
          </div>

          <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
            <div className="flex items-center space-x-1.5">
              <span className="w-2 h-2 rounded-full bg-slate-400" />
              <span className="text-[10px] uppercase font-bold text-slate-500">Offline</span>
            </div>
            <p className="text-xl font-black text-slate-700 mt-0.5">{offlineCount}</p>
            <span className="text-[10px] text-slate-400 font-medium">Off Duty</span>
          </div>

          <div className="bg-white p-3 rounded-xl border border-forest-200 shadow-2xs col-span-2 sm:col-span-1">
            <span className="text-[10px] uppercase font-bold text-forest-700 block">Active Workload</span>
            <p className="text-xl font-black text-forest-800 mt-0.5">{totalActiveWorkload} Cases</p>
            <span className="text-[10px] text-slate-500 font-medium">Queue in District</span>
          </div>
        </div>

        {/* Filter & Search Bar */}
        <div className="p-4 sm:px-6 border-b border-slate-200 bg-white flex flex-wrap items-center justify-between gap-3 flex-shrink-0">
          {/* Search Box */}
          <div className="relative flex-1 min-w-[240px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by officer name, officer code, mandal, or phone number..."
              className="w-full pl-9 pr-8 py-1.5 border border-slate-200 rounded-xl text-xs sm:text-sm placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-forest-600 bg-slate-50"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-600 text-xs"
              >
                ×
              </button>
            )}
          </div>

          {/* Status Filter Pills */}
          <div className="flex items-center space-x-1.5">
            {[
              { key: 'ALL', label: 'All Status' },
              { key: 'AVAILABLE', label: 'Available' },
              { key: 'BUSY', label: 'Busy' },
              { key: 'OFFLINE', label: 'Offline' }
            ].map((st) => (
              <button
                key={st.key}
                type="button"
                onClick={() => setStatusFilter(st.key as any)}
                className={`px-3 py-1 rounded-lg text-xs font-bold transition-all ${
                  statusFilter === st.key
                    ? st.key === 'AVAILABLE'
                      ? 'bg-emerald-600 text-white'
                      : st.key === 'BUSY'
                      ? 'bg-amber-600 text-white'
                      : st.key === 'OFFLINE'
                      ? 'bg-slate-700 text-white'
                      : 'bg-forest-700 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {st.label}
              </button>
            ))}
          </div>

          {/* Role Dropdown */}
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="border border-slate-300 rounded-xl px-2.5 py-1 text-xs font-semibold text-slate-700 focus:ring-1 focus:ring-forest-600 bg-white"
          >
            <option value="ALL">All Designations</option>
            <option value="MAO">MAO (Mandal Agri Officer)</option>
            <option value="AEO">AEO (Extension Officer)</option>
            <option value="SMS">SMS / KVK Scientist</option>
            <option value="ADA">ADA (Assistant Director)</option>
          </select>
        </div>

        {/* Scrollable Officers List */}
        <div className="p-4 sm:p-6 overflow-y-auto space-y-4 flex-1 bg-slate-50/50">
          {loading ? (
            <div className="py-16 text-center text-slate-500 space-y-2">
              <RefreshCw className="w-6 h-6 animate-spin mx-auto text-forest-700" />
              <p className="text-sm font-semibold">Synchronizing Multi-Officer Directory...</p>
            </div>
          ) : filteredOfficers.length === 0 ? (
            <div className="py-16 text-center text-slate-500 space-y-2 bg-white rounded-2xl border border-slate-200">
              <Users className="w-8 h-8 mx-auto text-slate-400" />
              <p className="text-sm font-bold text-slate-800">No Extension Officers Found</p>
              <p className="text-xs text-slate-500">
                No officers matched your current search and filter criteria.
              </p>
            </div>
          ) : (
            filteredOfficers.map((officer) => {
              const isAvailable = officer.availability_status === 'AVAILABLE';
              const isBusy = officer.availability_status === 'BUSY';
              const isCurrent = officer.id === currentOfficerId || officer.officer_code === 'AGRI-TS-WGL-042';

              return (
                <div
                  key={officer.id || officer.officer_code}
                  className={`bg-white rounded-2xl border p-4 sm:p-5 shadow-xs transition-all hover:shadow-md ${
                    isCurrent
                      ? 'border-forest-400 ring-2 ring-forest-600/20 bg-gradient-to-r from-forest-50/20 via-white to-white'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    {/* Left: Identity, Designation, Badges */}
                    <div className="space-y-2 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold bg-slate-100 text-slate-700 px-2 py-0.5 rounded border border-slate-200">
                          {officer.officer_code}
                        </span>

                        {/* Availability Status Badge */}
                        <span
                          className={`text-xs font-extrabold px-2.5 py-0.5 rounded-full flex items-center space-x-1.5 border ${
                            isAvailable
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-300'
                              : isBusy
                              ? 'bg-amber-50 text-amber-700 border-amber-300'
                              : 'bg-slate-100 text-slate-600 border-slate-300'
                          }`}
                        >
                          <span
                            className={`w-2 h-2 rounded-full ${
                              isAvailable
                                ? 'bg-emerald-500 animate-pulse'
                                : isBusy
                                ? 'bg-amber-500'
                                : 'bg-slate-400'
                            }`}
                          />
                          <span>{officer.availability_status}</span>
                        </span>

                        {isCurrent && (
                          <span className="text-[10px] bg-forest-800 text-emerald-300 px-2 py-0.5 rounded-full font-bold">
                            You (Active Session)
                          </span>
                        )}

                        <span className="text-xs text-slate-400 flex items-center space-x-1">
                          <Clock className="w-3 h-3" />
                          <span>{officer.last_active_at || 'Active now'}</span>
                        </span>
                      </div>

                      {/* Name & Department */}
                      <div>
                        <h4 className="text-base font-bold text-slate-900 flex items-center space-x-2">
                          <span>{officer.name}</span>
                          <CheckCircle2 className="w-4 h-4 text-forest-600" />
                        </h4>
                        <p className="text-xs font-semibold text-forest-800">
                          {officer.designation} • <span className="text-slate-500 font-normal">{officer.department}</span>
                        </p>
                      </div>

                      {/* Jurisdiction Mandals & Base Location */}
                      <div className="space-y-1 pt-1 text-xs text-slate-600">
                        <div className="flex items-start space-x-2">
                          <Building2 className="w-3.5 h-3.5 text-slate-400 flex-shrink-0 mt-0.5" />
                          <span className="font-medium text-slate-700">{officer.office_address}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                            Mandals:
                          </span>
                          {officer.mandals.map((m) => (
                            <span
                              key={m}
                              className="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded-md font-medium"
                            >
                              {m}
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>

                    {/* Right: Workload Meter & Direct Contact Actions */}
                    <div className="flex flex-col sm:flex-row md:flex-col items-start md:items-end justify-between gap-3 pt-3 md:pt-0 border-t md:border-t-0 border-slate-100 min-w-[220px]">
                      {/* Workload Metric */}
                      <div className="w-full md:text-right space-y-1">
                        <div className="flex items-center justify-between md:justify-end md:space-x-2 text-xs">
                          <span className="text-slate-500 font-medium">Active Workload:</span>
                          <span
                            className={`font-black ${
                              officer.active_tickets_count > 3
                                ? 'text-amber-700'
                                : officer.active_tickets_count > 0
                                ? 'text-forest-700'
                                : 'text-slate-400'
                            }`}
                          >
                            {officer.active_tickets_count} Active Cases
                          </span>
                        </div>

                        {/* Workload Progress Bar */}
                        <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              officer.active_tickets_count >= 4
                                ? 'bg-amber-500'
                                : officer.active_tickets_count > 0
                                ? 'bg-forest-600'
                                : 'bg-slate-300'
                            }`}
                            style={{
                              width: `${Math.min((officer.active_tickets_count / 6) * 100, 100)}%`
                            }}
                          />
                        </div>

                        <p className="text-[10px] text-slate-400">
                          {officer.resolved_tickets_count || 12} resolved this month
                        </p>
                      </div>

                      {/* Direct Call & Filter CTA Buttons */}
                      <div className="flex items-center space-x-2 w-full md:w-auto">
                        <a
                          href={`tel:${officer.phone_number}`}
                          className="flex-1 md:flex-initial flex items-center justify-center space-x-1.5 px-3 py-1.5 bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 rounded-xl text-xs font-bold transition-all shadow-2xs"
                        >
                          <Phone className="w-3.5 h-3.5 text-forest-700" />
                          <span>Call</span>
                        </a>

                        {officer.email && (
                          <a
                            href={`mailto:${officer.email}`}
                            title={officer.email}
                            className="p-1.5 bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 rounded-xl text-xs transition-all shadow-2xs"
                          >
                            <Mail className="w-3.5 h-3.5" />
                          </a>
                        )}

                        {onSelectOfficerFilter && (
                          <button
                            type="button"
                            onClick={() => {
                              onSelectOfficerFilter(officer.name, officer.mandals[0]);
                              onClose();
                            }}
                            className="flex-1 md:flex-initial flex items-center justify-center space-x-1 px-3 py-1.5 bg-forest-700 hover:bg-forest-800 text-white rounded-xl text-xs font-bold transition-all shadow-sm"
                          >
                            <span>View Queue</span>
                            <ChevronRight className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Modal Footer */}
        <div className="bg-slate-100 border-t border-slate-200 p-4 px-6 flex flex-wrap items-center justify-between text-xs text-slate-600 flex-shrink-0">
          <div className="flex items-center space-x-2">
            <span className="font-semibold text-slate-800">Automatic Load Distribution Active:</span>
            <span>Unassigned escalations automatically route to Available officers with lowest workload.</span>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-xl font-bold transition-all"
          >
            Close Directory
          </button>
        </div>
      </div>
    </div>
  );
};
