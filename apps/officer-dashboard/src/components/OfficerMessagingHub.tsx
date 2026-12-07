import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  CheckCheck,
  Clock,
  Loader2,
  MapPin,
  MessageSquare,
  Phone,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sprout,
  Tag,
  User,
  X
} from 'lucide-react';
import { api } from '../services/api';
import {
  DirectConversationItem,
  DirectMessageItem,
  FarmerDirectoryItem
} from '../types';

interface OfficerMessagingHubProps {
  initialTarget?: { farmerId: string; ticketId?: string | null } | null;
  onClearInitialTarget?: () => void;
  onUnreadCountChange?: (count: number) => void;
}

export const OfficerMessagingHub: React.FC<OfficerMessagingHubProps> = ({
  initialTarget,
  onClearInitialTarget,
  onUnreadCountChange
}) => {
  const [conversations, setConversations] = useState<DirectConversationItem[]>([]);
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<DirectMessageItem[]>([]);
  const [failedMessages, setFailedMessages] = useState<DirectMessageItem[]>([]);
  const [loadingConvs, setLoadingConvs] = useState(true);
  const [loadingMsgs, setLoadingMsgs] = useState(false);

  const [searchTerm, setSearchTerm] = useState('');
  const [farmerResults, setFarmerResults] = useState<FarmerDirectoryItem[]>([]);
  const [searchingFarmers, setSearchingFarmers] = useState(false);
  const [selectedFarmerProfile, setSelectedFarmerProfile] = useState<FarmerDirectoryItem | null>(null);

  const [draftText, setDraftText] = useState('');
  const [sending, setSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const selectedConv = conversations.find((c) => c.id === selectedConvId) || null;

  const syncUnreadTotal = (list: DirectConversationItem[]) => {
    const total = list.reduce((acc, c) => acc + (c.unread_count || 0), 0);
    onUnreadCountChange?.(total);
  };

  const loadConversations = async (silent = false) => {
    if (!silent) setLoadingConvs(true);
    try {
      const list = await api.listDirectConversations();
      setConversations(list);
      syncUnreadTotal(list);
    } catch (err) {
      if (!silent) setErrorBanner('Unable to load conversations. Check backend connection.');
    } finally {
      if (!silent) setLoadingConvs(false);
    }
  };

  const loadMessages = async (convId: string, silent = false) => {
    if (!silent) setLoadingMsgs(true);
    try {
      const data = await api.getDirectMessages(convId, 80, 0);
      setMessages(data.messages || []);
      await api.markDirectConversationRead(convId);
      setConversations((prev) => {
        const next = prev.map((c) => (c.id === convId ? { ...c, unread_count: 0 } : c));
        syncUnreadTotal(next);
        return next;
      });
    } catch (err) {
      if (!silent) setErrorBanner('Failed to load message history.');
    } finally {
      if (!silent) setLoadingMsgs(false);
    }
  };

  // Handle deep link from Farmer Profile / Ticket Modal ("Message Farmer")
  useEffect(() => {
    if (!initialTarget?.farmerId) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await api.startOrGetConversation(initialTarget.farmerId, initialTarget.ticketId);
        if (cancelled) return;
        const conv: DirectConversationItem = res.conversation;
        await loadConversations(true);
        setSelectedConvId(conv.id);
        setSelectedFarmerProfile(null);
        await loadMessages(conv.id);
      } catch {
        if (!cancelled) setErrorBanner('Could not open conversation with this farmer.');
      } finally {
        onClearInitialTarget?.();
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [initialTarget?.farmerId, initialTarget?.ticketId]);

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    if (selectedConvId) {
      loadMessages(selectedConvId);
    } else {
      setMessages([]);
    }
  }, [selectedConvId]);

  // Auto-scroll to latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, failedMessages.length, selectedConvId]);

  // WebSocket real-time updates + 4s polling fallback
  useEffect(() => {
    const wsUrl = api.getMessagingWebSocketUrl();
    let ws: WebSocket | null = null;
    let pingTimer: number | null = null;

    if (wsUrl) {
      try {
        ws = new WebSocket(wsUrl);
        ws.onopen = () => {
          pingTimer = window.setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send('ping');
            }
          }, 25000);
        };
        ws.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data);
            if (payload.event === 'new_message') {
              loadConversations(true);
              if (payload.conversation_id === selectedConvId) {
                loadMessages(payload.conversation_id, true);
              }
            } else if (payload.event === 'messages_read' || payload.event === 'messages_delivered') {
              if (payload.conversation_id === selectedConvId) {
                loadMessages(payload.conversation_id, true);
              }
            }
          } catch {
            // ignore pong/non-JSON
          }
        };
      } catch {
        // fallback polling handles updates
      }
    }

    const pollTimer = window.setInterval(() => {
      loadConversations(true);
      if (selectedConvId) {
        loadMessages(selectedConvId, true);
      }
    }, 4500);

    return () => {
      if (pingTimer) window.clearInterval(pingTimer);
      window.clearInterval(pollTimer);
      if (ws) ws.close();
    };
  }, [selectedConvId]);

  // Farmer directory search by name or phone
  useEffect(() => {
    const trimmed = searchTerm.trim();
    if (!trimmed) {
      setFarmerResults([]);
      return;
    }
    const timer = window.setTimeout(async () => {
      setSearchingFarmers(true);
      try {
        const list = await api.searchFarmers(trimmed);
        setFarmerResults(list);
      } catch {
        setFarmerResults([]);
      } finally {
        setSearchingFarmers(false);
      }
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchTerm]);

  const handleOpenFarmerProfile = async (farmerId: string) => {
    try {
      const prof = await api.getFarmerProfile(farmerId);
      setSelectedFarmerProfile(prof);
    } catch {
      setErrorBanner('Could not load farmer profile.');
    }
  };

  const handleMessageFarmer = async (farmer: FarmerDirectoryItem) => {
    try {
      const res = await api.startOrGetConversation(farmer.id);
      const conv: DirectConversationItem = res.conversation;
      setSelectedFarmerProfile(null);
      setSearchTerm('');
      setFarmerResults([]);
      await loadConversations(true);
      setSelectedConvId(conv.id);
    } catch {
      setErrorBanner('Could not start conversation with farmer.');
    }
  };

  const handleSend = async (retryMsg?: DirectMessageItem) => {
    if (!selectedConvId) return;
    const text = (retryMsg ? retryMsg.message_text : draftText).trim();
    if (!text) return;

    if (retryMsg) {
      setFailedMessages((prev) => prev.filter((m) => m.id !== retryMsg.id));
    } else {
      setDraftText('');
    }
    setSending(true);
    setErrorBanner(null);

    try {
      const res = await api.sendDirectMessage(selectedConvId, text);
      setMessages((prev) => [...prev, res.message]);
      await loadConversations(true);
    } catch {
      const failedItem: DirectMessageItem = {
        id: retryMsg?.id || `failed-${Date.now()}`,
        conversation_id: selectedConvId,
        sender_id: 'self',
        sender_role: 'extension_officer',
        message_text: text,
        created_at: new Date().toISOString(),
        localStatus: 'failed'
      };
      setFailedMessages((prev) => [...prev, failedItem]);
      setErrorBanner('Message could not be sent. Tap Retry below the message.');
    } finally {
      setSending(false);
    }
  };

  const formatTime = (iso?: string | null) => {
    if (!iso) return '';
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };

  const renderStatusTick = (msg: DirectMessageItem) => {
    if (msg.sender_role === 'farmer') return null;
    if (msg.read_at) {
      return <CheckCheck className="w-3.5 h-3.5 text-emerald-300 inline ml-1" aria-label="Read" />;
    }
    if (msg.delivered_at) {
      return <CheckCheck className="w-3.5 h-3.5 text-forest-200 inline ml-1" aria-label="Delivered" />;
    }
    return <Check className="w-3.5 h-3.5 text-forest-200/80 inline ml-1" aria-label="Sent" />;
  };

  const allDisplayedMessages = [...messages, ...failedMessages.filter((f) => f.conversation_id === selectedConvId)];

  return (
    <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden flex flex-col lg:flex-row h-[calc(100vh-11rem)] min-h-[560px]">
      {/* Left Sidebar: Search Farmers & Conversations */}
      <div className="w-full lg:w-96 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/60">
        <div className="p-4 border-b border-slate-200 bg-white space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900 flex items-center space-x-2">
              <MessageSquare className="w-4 h-4 text-forest-700" />
              <span>Farmer Messages</span>
            </h2>
            <button
              type="button"
              onClick={() => loadConversations()}
              className="p-1.5 rounded-lg text-slate-500 hover:text-forest-700 hover:bg-forest-50 transition-colors"
              title="Refresh conversations"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>

          {/* Search Farmers by Name or Phone */}
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search farmer by name or phone..."
              className="w-full pl-9 pr-8 py-2 text-sm bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-forest-500 focus:bg-white"
            />
            {searchTerm && (
              <button
                type="button"
                onClick={() => {
                  setSearchTerm('');
                  setFarmerResults([]);
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Search Results Drawer */}
        {searchTerm.trim() !== '' && (
          <div className="border-b border-emerald-200 bg-emerald-50/50 max-h-60 overflow-y-auto p-2 space-y-1">
            <p className="text-[11px] font-bold uppercase tracking-wider text-forest-800 px-2 py-1">
              Matching Farmers {searchingFarmers ? '(Searching...)' : `(${farmerResults.length})`}
            </p>
            {farmerResults.map((farmer) => (
              <button
                key={farmer.id}
                type="button"
                onClick={() => handleOpenFarmerProfile(farmer.id)}
                className="w-full text-left p-2.5 rounded-xl bg-white hover:bg-forest-50 border border-emerald-100 flex items-center justify-between transition-colors"
              >
                <div>
                  <p className="text-sm font-semibold text-slate-900">{farmer.full_name}</p>
                  <p className="text-xs text-slate-500 font-mono">{farmer.phone_number}</p>
                  <p className="text-[11px] text-forest-700">
                    {[farmer.village, farmer.mandal, farmer.district].filter(Boolean).join(', ') || 'Registered Farmer'}
                  </p>
                </div>
                <span className="text-xs font-semibold text-forest-700 bg-forest-100 px-2.5 py-1 rounded-lg">
                  Profile
                </span>
              </button>
            ))}
            {!searchingFarmers && farmerResults.length === 0 && (
              <p className="text-xs text-slate-500 px-2 py-2">No farmers found matching "{searchTerm}".</p>
            )}
          </div>
        )}

        {/* Selected Farmer Profile Card with "Message Farmer" Button */}
        {selectedFarmerProfile && (
          <div className="m-3 p-3.5 bg-white border-2 border-forest-300 rounded-2xl shadow-sm space-y-2.5">
            <div className="flex items-start justify-between">
              <div className="flex items-center space-x-2.5">
                <div className="bg-forest-100 text-forest-800 p-2 rounded-xl">
                  <User className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{selectedFarmerProfile.full_name}</h3>
                  <p className="text-xs text-slate-600 font-mono flex items-center space-x-1">
                    <Phone className="w-3 h-3" />
                    <span>{selectedFarmerProfile.phone_number}</span>
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedFarmerProfile(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="text-xs text-slate-600 space-y-1 bg-slate-50 p-2.5 rounded-xl">
              <p className="flex items-center space-x-1.5">
                <MapPin className="w-3.5 h-3.5 text-forest-600" />
                <span>
                  {[selectedFarmerProfile.village, selectedFarmerProfile.mandal, selectedFarmerProfile.district]
                    .filter(Boolean)
                    .join(', ') || 'Location not set'}
                </span>
              </p>
              <p className="flex items-center space-x-1.5">
                <Sprout className="w-3.5 h-3.5 text-forest-600" />
                <span>
                  {selectedFarmerProfile.primary_crop || 'Crop N/A'} •{' '}
                  {selectedFarmerProfile.land_size_acres ? `${selectedFarmerProfile.land_size_acres} Acres` : 'Land N/A'}
                  {selectedFarmerProfile.soil_type ? ` • ${selectedFarmerProfile.soil_type}` : ''}
                </span>
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleMessageFarmer(selectedFarmerProfile)}
              className="w-full py-2 px-3 bg-forest-700 hover:bg-forest-800 text-white text-sm font-semibold rounded-xl flex items-center justify-center space-x-2 transition-colors"
            >
              <MessageSquare className="w-4 h-4" />
              <span>Message Farmer</span>
            </button>
          </div>
        )}

        {/* Conversations List */}
        <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
          {loadingConvs ? (
            <div className="p-8 text-center text-slate-500 text-sm flex items-center justify-center space-x-2">
              <Loader2 className="w-4 h-4 animate-spin text-forest-700" />
              <span>Loading chats...</span>
            </div>
          ) : conversations.length === 0 ? (
            <div className="p-8 text-center text-slate-500 space-y-2">
              <MessageSquare className="w-8 h-8 mx-auto text-slate-300" />
              <p className="text-sm font-medium text-slate-700">No conversations yet</p>
              <p className="text-xs text-slate-500">
                Search for a farmer above or click &ldquo;Message Farmer&rdquo; on any ticket dossier.
              </p>
            </div>
          ) : (
            conversations.map((conv) => {
              const isSelected = conv.id === selectedConvId;
              return (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => setSelectedConvId(conv.id)}
                  className={`w-full text-left p-3.5 flex items-start space-x-3 transition-colors ${
                    isSelected ? 'bg-forest-50 border-l-4 border-l-forest-700' : 'hover:bg-white'
                  }`}
                >
                  <div className="w-10 h-10 rounded-full bg-forest-100 text-forest-800 font-bold flex items-center justify-center flex-shrink-0">
                    {(conv.other_party.name || 'F').charAt(0).toUpperCase()}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-bold text-slate-900 truncate">{conv.other_party.name}</p>
                      <span className="text-[11px] text-slate-400 flex-shrink-0">
                        {formatTime(conv.last_message_at)}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 mt-0.5">
                      <p className="text-xs text-slate-600 truncate">
                        {conv.last_message?.message_text || 'Conversation started'}
                      </p>
                      {conv.unread_count > 0 && (
                        <span className="bg-forest-700 text-white text-[10px] font-bold px-1.5 py-0.5 rounded-full min-w-[1.25rem] text-center">
                          {conv.unread_count}
                        </span>
                      )}
                    </div>
                    <div className="flex items-center flex-wrap gap-1.5 mt-1">
                      {conv.farmer_recently_contacted && (
                        <span className="text-[10px] font-semibold bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded">
                          Recently contacted
                        </span>
                      )}
                      {conv.related_ticket_number && (
                        <span className="text-[10px] font-mono bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded">
                          {conv.related_ticket_number}
                        </span>
                      )}
                      {conv.other_party.village && (
                        <span className="text-[10px] text-slate-500 truncate">
                          {conv.other_party.village}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Right Pane: Active Chat Thread */}
      <div className="flex-1 flex flex-col bg-slate-100/70">
        {!selectedConv ? (
          <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-slate-500 space-y-3">
            <div className="bg-forest-100 text-forest-700 p-4 rounded-2xl">
              <MessageSquare className="w-8 h-8" />
            </div>
            <h3 className="text-base font-bold text-slate-800">Bol Kisan Farmer-Officer Messaging</h3>
            <p className="text-sm max-w-md text-slate-500">
              Select a conversation on the left, or search for any farmer by name or phone number to start a direct chat.
            </p>
          </div>
        ) : (
          <>
            {/* Conversation Header */}
            <div className="px-5 py-3.5 bg-white border-b border-slate-200 flex items-center justify-between gap-3">
              <div className="flex items-center space-x-3 min-w-0">
                <div className="w-10 h-10 rounded-full bg-forest-700 text-white font-bold flex items-center justify-center flex-shrink-0">
                  {(selectedConv.other_party.name || 'F').charAt(0).toUpperCase()}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center space-x-2">
                    <h3 className="text-sm font-bold text-slate-900 truncate">
                      {selectedConv.other_party.name}
                    </h3>
                    {selectedConv.other_party.is_online && (
                      <span className="text-[10px] font-semibold text-emerald-700 bg-emerald-100 px-2 py-0.5 rounded-full">
                        Online
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 truncate">
                    {selectedConv.other_party.phone_number}
                    {selectedConv.other_party.village ? ` • ${selectedConv.other_party.village}` : ''}
                    {selectedConv.other_party.mandal ? `, ${selectedConv.other_party.mandal}` : ''}
                    {selectedConv.other_party.primary_crop ? ` • ${selectedConv.other_party.primary_crop}` : ''}
                  </p>
                </div>
              </div>
              {selectedConv.related_ticket_number && (
                <span className="inline-flex items-center space-x-1 text-xs font-mono bg-forest-50 text-forest-800 border border-forest-200 px-2.5 py-1 rounded-lg flex-shrink-0">
                  <Tag className="w-3.5 h-3.5" />
                  <span>{selectedConv.related_ticket_number}</span>
                </span>
              )}
            </div>

            {errorBanner && (
              <div className="px-4 py-2 bg-rose-50 border-b border-rose-200 text-xs text-rose-700 flex items-center justify-between">
                <span>{errorBanner}</span>
                <button type="button" onClick={() => setErrorBanner(null)} className="font-semibold underline">
                  Dismiss
                </button>
              </div>
            )}

            {/* Message History */}
            <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-3">
              {loadingMsgs ? (
                <div className="flex items-center justify-center py-12 text-slate-500 text-sm space-x-2">
                  <Loader2 className="w-4 h-4 animate-spin text-forest-700" />
                  <span>Loading messages...</span>
                </div>
              ) : allDisplayedMessages.length === 0 ? (
                <div className="text-center py-12 text-slate-500 text-sm">
                  No messages yet. Send the first message to {selectedConv.other_party.name}.
                </div>
              ) : (
                allDisplayedMessages.map((msg) => {
                  const isOfficer = msg.sender_role !== 'farmer';
                  const isFailed = msg.localStatus === 'failed';
                  return (
                    <div key={msg.id} className={`flex ${isOfficer ? 'justify-end' : 'justify-start'}`}>
                      <div
                        className={`max-w-[78%] sm:max-w-[68%] rounded-2xl px-4 py-2.5 shadow-xs ${
                          isFailed
                            ? 'bg-rose-600 text-white rounded-br-sm'
                            : isOfficer
                            ? 'bg-forest-700 text-white rounded-br-sm'
                            : 'bg-white text-slate-900 border border-slate-200 rounded-bl-sm'
                        }`}
                      >
                        <p className="text-sm whitespace-pre-wrap break-words leading-relaxed">
                          {msg.message_text}
                        </p>
                        <div
                          className={`mt-1 flex items-center justify-end space-x-1 text-[10px] ${
                            isOfficer || isFailed ? 'text-forest-100' : 'text-slate-400'
                          }`}
                        >
                          {isFailed ? (
                            <button
                              type="button"
                              onClick={() => handleSend(msg)}
                              className="inline-flex items-center space-x-1 font-bold text-white underline"
                            >
                              <RotateCcw className="w-3 h-3" />
                              <span>Failed • Tap to Retry</span>
                            </button>
                          ) : (
                            <>
                              <Clock className="w-2.5 h-2.5 opacity-75" />
                              <span>{formatTime(msg.created_at)}</span>
                              {renderStatusTick(msg)}
                            </>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="p-3.5 bg-white border-t border-slate-200 flex items-center space-x-2.5"
            >
              <input
                type="text"
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder={`Message ${selectedConv.other_party.name}...`}
                className="flex-1 px-4 py-2.5 text-sm bg-slate-50 border border-slate-200 rounded-full focus:outline-none focus:ring-2 focus:ring-forest-500 focus:bg-white"
              />
              <button
                type="submit"
                disabled={sending || !draftText.trim()}
                className="p-2.5 rounded-full bg-forest-700 hover:bg-forest-800 disabled:bg-slate-300 text-white transition-colors flex items-center justify-center"
                title="Send message"
              >
                {sending ? <Loader2 className="w-5 h-5 animate-spin" /> : <Send className="w-5 h-5" />}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
};
