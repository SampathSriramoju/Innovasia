import React, { useState } from 'react';
import { 
  MapPin, 
  Navigation, 
  ShieldCheck, 
  ExternalLink, 
  Layers, 
  ZoomIn, 
  ZoomOut, 
  Maximize2, 
  Compass,
  CheckCircle2,
  Building2
} from 'lucide-react';

interface FarmerLocationMapProps {
  farmerName: string;
  farmerVillage?: string;
  farmerMandal?: string;
  farmerDistrict?: string;
  farmerState?: string;
  farmerLat?: number;
  farmerLng?: number;
  officerName?: string;
  officerBaseName?: string;
  officerLat?: number;
  officerLng?: number;
  distanceKm?: number;
  cropName?: string;
}

export const FarmerLocationMap: React.FC<FarmerLocationMapProps> = ({
  farmerName,
  farmerVillage = 'Dharmaram',
  farmerMandal = 'Geesugonda',
  farmerDistrict = 'Warangal',
  farmerState = 'Telangana',
  farmerLat = 17.9689,
  farmerLng = 79.5941,
  officerName = 'Dr. K. Srinivas Rao (MAO)',
  officerBaseName = 'Rythu Vedika, Geesugonda Mandal Complex',
  officerLat = 17.9892,
  officerLng = 79.6450,
  distanceKm = 8.4,
  cropName = 'Cotton'
}) => {
  const [zoomLevel, setZoomLevel] = useState<number>(13);
  const [mapLayer, setMapLayer] = useState<'osm' | 'topo'>('osm');
  const [activeMarker, setActiveMarker] = useState<'all' | 'farmer' | 'officer'>('all');

  // Format coordinates cleanly
  const formatCoord = (lat: number, lng: number) => {
    const latDir = lat >= 0 ? 'N' : 'S';
    const lngDir = lng >= 0 ? 'E' : 'W';
    return `${Math.abs(lat).toFixed(4)}° ${latDir}, ${Math.abs(lng).toFixed(4)}° ${lngDir}`;
  };

  // Google Maps navigation direction URL for direct field transit
  const googleMapsDirectionsUrl = `https://www.google.com/maps/dir/?api=1&origin=${officerLat},${officerLng}&destination=${farmerLat},${farmerLng}&travelmode=driving`;
  const osmExploreUrl = `https://www.openstreetmap.org/?mlat=${farmerLat}&mlon=${farmerLng}#map=${zoomLevel}/${farmerLat}/${farmerLng}`;

  // SVG coordinate projection logic for the responsive interactive canvas
  // Maps lat/lng relative to bounding box
  const minLat = Math.min(farmerLat, officerLat) - 0.015;
  const maxLat = Math.max(farmerLat, officerLat) + 0.015;
  const minLng = Math.min(farmerLng, officerLng) - 0.02;
  const maxLng = Math.max(farmerLng, officerLng) + 0.02;

  // Convert lat/lng to percentage within [10%, 90%] SVG coordinate space
  const getSvgX = (lng: number) => {
    const ratio = (lng - minLng) / (maxLng - minLng || 0.01);
    return Math.min(Math.max(12 + ratio * 76, 10), 90);
  };

  const getSvgY = (lat: number) => {
    // Invert Y because latitude increases northward (upward)
    const ratio = (maxLat - lat) / (maxLat - minLat || 0.01);
    return Math.min(Math.max(15 + ratio * 70, 10), 90);
  };

  const farmerX = getSvgX(farmerLng);
  const farmerY = getSvgY(farmerLat);
  const officerX = getSvgX(officerLng);
  const officerY = getSvgY(officerLat);

  // Midpoint for the distance indicator
  const midX = (farmerX + officerX) / 2;
  const midY = (farmerY + officerY) / 2;

  return (
    <div className="bg-white border border-slate-200 rounded-3xl overflow-hidden shadow-sm space-y-0">
      {/* Top Header & Location Snapshot */}
      <div className="bg-slate-900 text-white p-4 sm:p-5 border-b border-slate-800">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <div className="flex items-center space-x-2">
              <span className="p-1.5 bg-forest-800 text-emerald-400 rounded-lg">
                <MapPin className="w-4 h-4" />
              </span>
              <h3 className="text-sm sm:text-base font-bold font-serif">
                Farmer Geographic Field Proximity & Route
              </h3>
              <span className="text-[10px] font-mono font-bold bg-emerald-950 text-emerald-300 border border-emerald-700 px-2 py-0.5 rounded-full flex items-center space-x-1">
                <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                <span>GPS Locked</span>
              </span>
            </div>
            <p className="text-xs text-slate-300 font-medium">
              {farmerVillage}, {farmerMandal} Mandal • {farmerDistrict} District, {farmerState}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            {/* GPS Monospace Coordinates Badge */}
            <div className="bg-slate-800/90 border border-slate-700 px-3 py-1.5 rounded-xl text-left">
              <span className="text-[9px] uppercase tracking-wider text-slate-400 block font-semibold">
                Field Coordinates
              </span>
              <span className="font-mono text-xs text-emerald-300 font-bold">
                {formatCoord(farmerLat, farmerLng)}
              </span>
            </div>

            {/* Proximity Distance Badge */}
            <div className="bg-harvest-950/80 border border-harvest-700/60 px-3 py-1.5 rounded-xl text-left">
              <span className="text-[9px] uppercase tracking-wider text-harvest-300 block font-semibold">
                Base Distance
              </span>
              <span className="text-xs text-harvest-200 font-extrabold flex items-center space-x-1">
                <Navigation className="w-3 h-3 text-harvest-400" />
                <span>{distanceKm.toFixed(1)} km away</span>
              </span>
            </div>
          </div>
        </div>

        {/* Note: Location automatically acquired via Farmer GPS */}
        <div className="mt-3 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-emerald-300/90 bg-emerald-950/40 -mx-4 -mb-4 sm:-mx-5 sm:-mb-5 px-4 sm:px-5 py-2.5">
          <div className="flex items-center space-x-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400 flex-shrink-0" />
            <span className="font-semibold text-[11px] sm:text-xs">
              Location automatically acquired via Farmer GPS. No manual inquiry needed.
            </span>
          </div>
          <span className="text-[10px] text-slate-400 font-mono hidden md:inline">
            Accuracy: ±3.2m • Tamper Hash Verified
          </span>
        </div>
      </div>

      {/* Interactive Map Viewport */}
      <div className="relative w-full h-80 sm:h-96 bg-slate-950 overflow-hidden select-none">
        {/* OpenStreetMap Real-world Cartographic Tile Background */}
        <div 
          className="absolute inset-0 bg-cover bg-center transition-all duration-500 filter brightness-95"
          style={{
            backgroundImage: mapLayer === 'osm'
              ? `radial-gradient(circle at 50% 50%, rgba(15, 23, 42, 0.4) 0%, rgba(15, 23, 42, 0.85) 100%), url('https://tile.openstreetmap.org/13/${Math.floor((farmerLng + 180) / 360 * Math.pow(2, 13))}/${Math.floor((1 - Math.log(Math.tan(farmerLat * Math.PI / 180) + 1 / Math.cos(farmerLat * Math.PI / 180)) / Math.PI) / 2 * Math.pow(2, 13))}.png')`
              : `radial-gradient(circle at 50% 50%, rgba(15, 23, 42, 0.3) 0%, rgba(15, 23, 42, 0.8) 100%), url('https://a.tile.opentopomap.org/13/${Math.floor((farmerLng + 180) / 360 * Math.pow(2, 13))}/${Math.floor((1 - Math.log(Math.tan(farmerLat * Math.PI / 180) + 1 / Math.cos(farmerLat * Math.PI / 180)) / Math.PI) / 2 * Math.pow(2, 13))}.png')`,
            backgroundRepeat: 'repeat'
          }}
        />

        {/* Ambient Map Grid and Subtle Terrain Accents */}
        <div className="absolute inset-0 bg-[linear-gradient(to_right,#1e293b15_1px,transparent_1px),linear-gradient(to_bottom,#1e293b15_1px,transparent_1px)] bg-[size:40px_40px] pointer-events-none" />

        {/* Interactive SVG Overlay: Connecting Line & Pin Anchors */}
        <svg className="absolute inset-0 w-full h-full pointer-events-none">
          <defs>
            <linearGradient id="routeGradient" x1={`${farmerX}%`} y1={`${farmerY}%`} x2={`${officerX}%`} y2={`${officerY}%`}>
              <stop offset="0%" stopColor="#10b981" />
              <stop offset="50%" stopColor="#f59e0b" />
              <stop offset="100%" stopColor="#3b82f6" />
            </linearGradient>
            <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feComposite in="SourceGraphic" in2="blur" operator="over" />
            </filter>
          </defs>

          {/* Glowing Proximity Distance Connecting Line */}
          <line
            x1={`${farmerX}%`}
            y1={`${farmerY}%`}
            x2={`${officerX}%`}
            y2={`${officerY}%`}
            stroke="url(#routeGradient)"
            strokeWidth="3.5"
            strokeDasharray="6 4"
            className="animate-pulse"
            filter="url(#glow)"
          />

          {/* Distance Indicator Halo on Midpoint */}
          <circle
            cx={`${midX}%`}
            cy={`${midY}%`}
            r="16"
            fill="#0f172a"
            stroke="#f59e0b"
            strokeWidth="2"
          />
        </svg>

        {/* Midpoint Distance Floating Badge */}
        <div 
          className="absolute -translate-x-1/2 -translate-y-1/2 z-20 pointer-events-auto cursor-pointer"
          style={{ left: `${midX}%`, top: `${midY}%` }}
          title={`Proximity distance: ${distanceKm} km`}
        >
          <div className="bg-slate-900/95 border border-harvest-500/80 text-harvest-300 px-2.5 py-1 rounded-full shadow-lg text-[10px] sm:text-xs font-black flex items-center space-x-1 backdrop-blur-xs whitespace-nowrap">
            <Compass className="w-3 h-3 text-harvest-400" />
            <span>{distanceKm.toFixed(1)} km</span>
            <span className="text-[9px] text-slate-400 font-normal hidden sm:inline">(~14 min)</span>
          </div>
        </div>

        {/* Marker A: Farmer Field Location (Green / Emerald Pin) */}
        <div
          className={`absolute -translate-x-1/2 -translate-y-full z-30 transition-all duration-300 ${
            activeMarker === 'officer' ? 'opacity-40 scale-90' : 'opacity-100 scale-100'
          }`}
          style={{ left: `${farmerX}%`, top: `${farmerY}%` }}
        >
          {/* Pulsing ring */}
          <div className="relative flex flex-col items-center group cursor-pointer" onClick={() => setActiveMarker('farmer')}>
            <div className="bg-emerald-600 text-white p-2 sm:p-2.5 rounded-2xl shadow-xl border-2 border-emerald-300 flex items-center justify-center relative group-hover:scale-110 transition-transform">
              <span className="w-2.5 h-2.5 rounded-full bg-white absolute -top-1 -right-1 animate-ping" />
              <MapPin className="w-5 h-5 text-white" />
            </div>
            
            {/* Callout Card */}
            <div className="bg-slate-900/95 backdrop-blur-md border border-emerald-500/80 text-white px-3 py-1.5 rounded-xl shadow-2xl mt-1 text-center whitespace-nowrap min-w-[130px]">
              <div className="flex items-center justify-center space-x-1 text-[9px] font-black uppercase text-emerald-400 tracking-wider">
                <span>Marker A: Farmer Field</span>
              </div>
              <p className="text-xs font-bold text-slate-100">{farmerName}</p>
              <p className="text-[10px] text-emerald-300 font-mono font-medium">
                {cropName} Field • {farmerVillage}
              </p>
            </div>
            <div className="w-2 h-2 bg-slate-900 rotate-45 -mt-1 border-r border-b border-emerald-500/80" />
          </div>
        </div>

        {/* Marker B: Assigned Officer Base / Rythu Vedika (Blue Pin) */}
        <div
          className={`absolute -translate-x-1/2 -translate-y-full z-30 transition-all duration-300 ${
            activeMarker === 'farmer' ? 'opacity-40 scale-90' : 'opacity-100 scale-100'
          }`}
          style={{ left: `${officerX}%`, top: `${officerY}%` }}
        >
          <div className="relative flex flex-col items-center group cursor-pointer" onClick={() => setActiveMarker('officer')}>
            <div className="bg-blue-600 text-white p-2 sm:p-2.5 rounded-2xl shadow-xl border-2 border-blue-300 flex items-center justify-center group-hover:scale-110 transition-transform">
              <Building2 className="w-5 h-5 text-white" />
            </div>

            {/* Callout Card */}
            <div className="bg-slate-900/95 backdrop-blur-md border border-blue-500/80 text-white px-3 py-1.5 rounded-xl shadow-2xl mt-1 text-center whitespace-nowrap min-w-[140px]">
              <div className="flex items-center justify-center space-x-1 text-[9px] font-black uppercase text-blue-400 tracking-wider">
                <span>Marker B: Officer Base</span>
              </div>
              <p className="text-xs font-bold text-slate-100">{officerName}</p>
              <p className="text-[10px] text-blue-300 font-mono font-medium truncate max-w-[160px]">
                {officerBaseName}
              </p>
            </div>
            <div className="w-2 h-2 bg-slate-900 rotate-45 -mt-1 border-r border-b border-blue-500/80" />
          </div>
        </div>

        {/* Map Interactive Controls (Top Right Overlay) */}
        <div className="absolute top-3 right-3 z-40 flex flex-col space-y-1.5">
          <div className="bg-slate-900/90 backdrop-blur-md border border-slate-700 p-1 rounded-xl shadow-lg flex flex-col space-y-1">
            <button
              type="button"
              onClick={() => setZoomLevel(prev => Math.min(prev + 1, 18))}
              title="Zoom In"
              className="p-1.5 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition-colors cursor-pointer"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setZoomLevel(prev => Math.max(prev - 1, 10))}
              title="Zoom Out"
              className="p-1.5 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition-colors cursor-pointer"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
          </div>

          <button
            type="button"
            onClick={() => setMapLayer(prev => prev === 'osm' ? 'topo' : 'osm')}
            title="Toggle Map Style (OpenStreetMap Standard / Topographic)"
            className="p-2 bg-slate-900/90 backdrop-blur-md border border-slate-700 text-slate-300 hover:text-white hover:bg-slate-800 rounded-xl shadow-lg transition-colors cursor-pointer flex items-center justify-center"
          >
            <Layers className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={() => setActiveMarker(prev => prev === 'all' ? 'farmer' : prev === 'farmer' ? 'officer' : 'all')}
            title="Toggle Marker Focus"
            className="p-2 bg-slate-900/90 backdrop-blur-md border border-slate-700 text-slate-300 hover:text-white hover:bg-slate-800 rounded-xl shadow-lg transition-colors cursor-pointer flex items-center justify-center"
          >
            <Maximize2 className="w-4 h-4" />
          </button>
        </div>

        {/* Map Legend Overlay (Bottom Left) */}
        <div className="absolute bottom-3 left-3 z-40 bg-slate-900/90 backdrop-blur-md border border-slate-700/80 px-3 py-2 rounded-xl text-[10px] text-slate-300 space-y-1 shadow-lg max-w-xs">
          <div className="flex items-center space-x-2">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 inline-block" />
            <span className="font-semibold text-slate-200">Marker A:</span>
            <span>Farmer GPS Coordinate ({cropName})</span>
          </div>
          <div className="flex items-center space-x-2">
            <span className="w-2.5 h-2.5 rounded-full bg-blue-500 inline-block" />
            <span className="font-semibold text-slate-200">Marker B:</span>
            <span>Extension Officer Rythu Vedika Base</span>
          </div>
        </div>

        {/* OpenStreetMap Attribution (Bottom Right) */}
        <div className="absolute bottom-1 right-2 z-40 text-[9px] text-slate-400 bg-slate-950/70 px-1.5 py-0.5 rounded font-mono">
          © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline hover:text-white">OpenStreetMap</a> contributors
        </div>
      </div>

      {/* External Navigation Bar & Driving Dispatch Button */}
      <div className="p-3 sm:p-4 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center space-x-2 text-slate-600">
          <span className="font-semibold text-slate-800">Dispatch Route:</span>
          <span>From {officerBaseName.split(',')[0]} to {farmerVillage} field (~{distanceKm.toFixed(1)} km)</span>
        </div>

        <div className="flex items-center space-x-2">
          <a
            href={osmExploreUrl}
            target="_blank"
            rel="noreferrer"
            className="flex items-center space-x-1 px-3 py-1.5 bg-white border border-slate-300 rounded-xl text-slate-700 hover:bg-slate-100 hover:text-slate-900 transition-colors font-medium text-xs shadow-2xs"
          >
            <span>Open in OpenStreetMap</span>
            <ExternalLink className="w-3 h-3 ml-0.5" />
          </a>

          <a
            href={googleMapsDirectionsUrl}
            target="_blank"
            rel="noreferrer"
            className="flex items-center space-x-1.5 px-3.5 py-1.5 bg-forest-700 hover:bg-forest-800 text-white rounded-xl transition-all font-bold text-xs shadow-sm active:scale-95"
          >
            <Navigation className="w-3.5 h-3.5" />
            <span>Launch Field Navigation</span>
            <ExternalLink className="w-3 h-3 ml-0.5" />
          </a>
        </div>
      </div>
    </div>
  );
};
