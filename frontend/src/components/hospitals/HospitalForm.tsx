import React, { useEffect, useState } from 'react';
import { hospitalLocationsApi } from '../../services/hospitalLocationsApi';
import {
  GeolocationError,
  type GeolocationPermissionState,
  type LocationMonitoringProvider,
} from '../../services/locationProvider';
import type {
  HospitalLocation,
  HospitalLocationPayload,
  HospitalSearchResult,
  NearbyHospitalResult,
  ReminderOption,
} from '../../types/hospitalLocations';
import { HospitalMapPicker, type SearchCenterPoint } from './HospitalMapPicker';

interface HospitalFormProps {
  reminders: ReminderOption[];
  editingHospital: HospitalLocation | null;
  geoProvider: LocationMonitoringProvider;
  submitting: boolean;
  errorMessage: string | null;
  onPermissionChange?: (state: GeolocationPermissionState) => void;
  onSubmit: (payload: HospitalLocationPayload) => Promise<boolean>;
  onCancelEdit: () => void;
}

const PRESET_RADII = [200, 500, 1000] as const;
const SEARCH_RADII = [2000, 5000, 10000, 15000, 25000] as const;

function formatDistance(meters: number, centerKind?: 'searched_place' | 'device_gps'): string {
  const distText = meters >= 1000 ? `${(meters / 1000).toFixed(1)} km` : `${meters} m`;
  return centerKind === 'searched_place'
    ? `${distText} from searched location`
    : `${distText} away`;
}

export const HospitalForm: React.FC<HospitalFormProps> = ({
  reminders,
  editingHospital,
  geoProvider,
  submitting,
  errorMessage,
  onPermissionChange,
  onSubmit,
  onCancelEdit,
}) => {
  // Unified place geocoding + Overpass discovery OR explicit device GPS lookup
  const [placeQuery, setPlaceQuery] = useState('');
  const [searchRadiusMeters, setSearchRadiusMeters] = useState(5000);
  const [searchCenter, setSearchCenter] = useState<SearchCenterPoint | null>(null);
  const [discoveredResults, setDiscoveredResults] = useState<NearbyHospitalResult[]>([]);
  const [discoveryLoading, setDiscoveryLoading] = useState(false);
  const [discoveryError, setDiscoveryError] = useState<string | null>(null);
  const [permissionDenied, setPermissionDenied] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [unmappedPlaceMessage, setUnmappedPlaceMessage] = useState<string | null>(null);

  // Secondary direct facility name lookup (Nominatim candidates)
  const [directQuery, setDirectQuery] = useState('');
  const [directResults, setDirectResults] = useState<HospitalSearchResult[]>([]);
  const [directSearching, setDirectSearching] = useState(false);
  const [directSearchError, setDirectSearchError] = useState<string | null>(null);

  // Form fields
  const [hospitalName, setHospitalName] = useState('');
  const [address, setAddress] = useState('');
  const [latInput, setLatInput] = useState('');
  const [lonInput, setLonInput] = useState('');
  const [radiusMode, setRadiusMode] = useState<'preset' | 'custom'>('preset');
  const [radiusMeters, setRadiusMeters] = useState(500);
  const [linkedReminderId, setLinkedReminderId] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    if (editingHospital) {
      setHospitalName(editingHospital.hospital_name);
      setAddress(editingHospital.address ?? '');
      setLatInput(String(editingHospital.latitude));
      setLonInput(String(editingHospital.longitude));
      const isPreset = PRESET_RADII.includes(editingHospital.radius_meters as 200 | 500 | 1000);
      setRadiusMode(isPreset ? 'preset' : 'custom');
      setRadiusMeters(editingHospital.radius_meters);
      setLinkedReminderId(editingHospital.linked_reminder_id ?? '');
      setEnabled(editingHospital.enabled);
      setValidationError(null);
    } else {
      setHospitalName('');
      setAddress('');
      setLatInput('');
      setLonInput('');
      setRadiusMode('preset');
      setRadiusMeters(500);
      setLinkedReminderId('');
      setEnabled(true);
      setValidationError(null);
    }
  }, [editingHospital]);

  const parsedLat = latInput.trim() === '' ? null : Number(latInput);
  const parsedLon = lonInput.trim() === '' ? null : Number(lonInput);

  // Search hospitals around ANY city/locality/PIN code WITHOUT calling browser geolocation
  const runPlaceSearch = async (queryText: string, radius: number) => {
    const q = queryText.trim();
    if (q.length < 2) {
      setDiscoveryError('Enter at least 2 characters for a city, area, locality, or PIN code.');
      return;
    }

    setDiscoveryLoading(true);
    setDiscoveryError(null);
    setPermissionDenied(false);
    setUnmappedPlaceMessage(null);

    try {
      const response = await hospitalLocationsApi.searchHospitalsByPlace(q, radius);
      setHasSearched(true);
      if (!response.resolved_place) {
        setSearchCenter(null);
        setDiscoveredResults([]);
        setUnmappedPlaceMessage(
          `Could not find a location matching "${q}". Try adding the city or state name, or select a point manually on the map.`,
        );
        return;
      }

      setSearchCenter({
        kind: 'searched_place',
        label: response.resolved_place.display_name,
        latitude: response.resolved_place.latitude,
        longitude: response.resolved_place.longitude,
      });
      setDiscoveredResults(response.results);
      // Clear manual selection so map auto-fits the newly searched place + hospital markers
      if (!editingHospital) {
        setLatInput('');
        setLonInput('');
      }
    } catch (err) {
      setDiscoveryError(
        err instanceof Error
          ? err.message
          : 'Could not search hospitals for that place. Try manual coordinates or pick on the map.',
      );
    } finally {
      setDiscoveryLoading(false);
    }
  };

  // Search around device GPS coordinates ONLY when explicitly triggered by user
  const handleFindNearMe = async () => {
    setDiscoveryLoading(true);
    setDiscoveryError(null);
    setPermissionDenied(false);
    setUnmappedPlaceMessage(null);

    try {
      const pos = await geoProvider.getCurrentPositionOnce();
      setSearchCenter({
        kind: 'device_gps',
        label: 'Your current GPS location',
        latitude: pos.latitude,
        longitude: pos.longitude,
        accuracy_meters: pos.accuracy_meters,
      });
      onPermissionChange?.('granted');
      const response = await hospitalLocationsApi.searchNearbyHospitals(
        pos.latitude,
        pos.longitude,
        searchRadiusMeters,
      );
      setDiscoveredResults(response.results);
      setHasSearched(true);
      if (!editingHospital) {
        setLatInput('');
        setLonInput('');
      }
    } catch (err) {
      if (err instanceof GeolocationError && err.code === 'permission_denied') {
        setPermissionDenied(true);
        onPermissionChange?.('denied');
      }
      setDiscoveryError(
        err instanceof Error
          ? err.message
          : 'Unable to determine your current location. Use place search above instead.',
      );
    } finally {
      setDiscoveryLoading(false);
    }
  };

  const handleRadiusSelectChange = async (newRadius: number) => {
    setSearchRadiusMeters(newRadius);
    if (!searchCenter) return;

    if (searchCenter.kind === 'searched_place' && placeQuery.trim().length >= 2) {
      await runPlaceSearch(placeQuery, newRadius);
    } else if (searchCenter.kind === 'device_gps') {
      setDiscoveryLoading(true);
      setDiscoveryError(null);
      try {
        const res = await hospitalLocationsApi.searchNearbyHospitals(
          searchCenter.latitude,
          searchCenter.longitude,
          newRadius,
        );
        setDiscoveredResults(res.results);
      } catch (err) {
        setDiscoveryError(err instanceof Error ? err.message : 'Unable to refresh hospitals.');
      } finally {
        setDiscoveryLoading(false);
      }
    }
  };

  const populateFormFromResult = (item: NearbyHospitalResult) => {
    setHospitalName(item.hospital_name);
    setAddress(item.address ?? '');
    setLatInput(String(item.latitude));
    setLonInput(String(item.longitude));
    setValidationError(null);
  };

  const handleSaveDiscoveredHospital = async (item: NearbyHospitalResult) => {
    populateFormFromResult(item);
    const effectiveRadius =
      Number.isFinite(radiusMeters) && radiusMeters >= 100 && radiusMeters <= 10000
        ? Math.round(radiusMeters)
        : 500;
    const ok = await onSubmit({
      hospital_name: item.hospital_name,
      address: item.address ?? null,
      latitude: item.latitude,
      longitude: item.longitude,
      radius_meters: effectiveRadius,
      linked_reminder_id: linkedReminderId || null,
      enabled,
    });
    if (ok && !editingHospital) {
      setHospitalName('');
      setAddress('');
      setLatInput('');
      setLonInput('');
      setLinkedReminderId('');
    }
  };

  const handleDirectSearch = async () => {
    const q = directQuery.trim();
    if (q.length < 2) {
      setDirectSearchError('Enter at least 2 characters to look up a specific hospital.');
      return;
    }
    setDirectSearching(true);
    setDirectSearchError(null);
    try {
      const results = await hospitalLocationsApi.searchHospitals(q);
      setDirectResults(results);
      if (results.length === 0) {
        setDirectSearchError('No matching hospital found. Click directly on the map instead.');
      }
    } catch (err) {
      setDirectSearchError(err instanceof Error ? err.message : 'Hospital lookup failed.');
    } finally {
      setDirectSearching(false);
    }
  };

  const handleSelectCandidate = (item: HospitalSearchResult) => {
    setHospitalName(item.hospital_name);
    setAddress(item.address);
    setLatInput(String(item.latitude));
    setLonInput(String(item.longitude));
    setDirectResults([]);
    setDirectSearchError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    const trimmedName = hospitalName.trim();
    if (!trimmedName) {
      setValidationError('Please enter a hospital name.');
      return;
    }
    if (
      parsedLat === null ||
      parsedLon === null ||
      !Number.isFinite(parsedLat) ||
      !Number.isFinite(parsedLon) ||
      parsedLat < -90 ||
      parsedLat > 90 ||
      parsedLon < -180 ||
      parsedLon > 180
    ) {
      setValidationError('Please enter or select valid hospital latitude (-90..90) and longitude (-180..180).');
      return;
    }
    if (!Number.isFinite(radiusMeters) || radiusMeters < 100 || radiusMeters > 10000) {
      setValidationError('Geofence radius must be between 100 m and 10,000 m.');
      return;
    }

    const ok = await onSubmit({
      hospital_name: trimmedName,
      address: address.trim() ? address.trim() : null,
      latitude: parsedLat,
      longitude: parsedLon,
      radius_meters: Math.round(radiusMeters),
      linked_reminder_id: linkedReminderId || null,
      enabled,
    });

    if (ok && !editingHospital) {
      setHospitalName('');
      setAddress('');
      setLatInput('');
      setLonInput('');
      setLinkedReminderId('');
      setDirectQuery('');
      setDirectResults([]);
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">
          {editingHospital ? 'Edit Hospital Location' : 'Add Hospital Location'}
        </h2>
        {editingHospital && (
          <button
            type="button"
            onClick={onCancelEdit}
            className="rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
          >
            Cancel editing
          </button>
        )}
      </div>

      {/* Primary Place Search & Optional GPS Discovery */}
      <div className="mt-4 space-y-3 rounded-md border border-indigo-200 bg-indigo-50/50 p-4">
        <div className="space-y-1">
          <h3 className="text-sm font-semibold text-slate-900">
            Search Hospitals by City, Area, PIN Code, or Near You
          </h3>
          <p className="text-xs text-slate-700">
            Enter any place name (for example <em>Gandhipuram Coimbatore</em>, <em>Pollachi</em>,{' '}
            <em>RS Puram</em>, or a PIN code) to see real hospitals around that area without using
            your GPS. Or choose <strong>Find Hospitals Near Me</strong> to use your current device
            location once (never stored as movement history).
          </p>
        </div>

        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-[220px] flex-1">
            <label htmlFor="place-search-input" className="block text-xs font-medium text-slate-800">
              City, area, locality, PIN code, or address
            </label>
            <input
              id="place-search-input"
              type="search"
              value={placeQuery}
              onChange={(e) => setPlaceQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void runPlaceSearch(placeQuery, searchRadiusMeters);
                }
              }}
              placeholder="e.g. Gandhipuram Coimbatore, Pollachi, Chennai, RS Puram"
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            />
          </div>

          <div>
            <label htmlFor="search-radius-select" className="block text-xs font-medium text-slate-800">
              Search radius
            </label>
            <select
              id="search-radius-select"
              value={searchRadiusMeters}
              onChange={(e) => void handleRadiusSelectChange(Number(e.target.value))}
              className="mt-1 rounded-md border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900"
            >
              {SEARCH_RADII.map((r) => (
                <option key={r} value={r}>
                  {r / 1000} km
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            disabled={discoveryLoading}
            onClick={() => void runPlaceSearch(placeQuery, searchRadiusMeters)}
            className="rounded-md bg-indigo-700 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-800 disabled:opacity-50"
          >
            {discoveryLoading ? 'Searching…' : 'Search Area'}
          </button>

          <button
            type="button"
            disabled={discoveryLoading}
            onClick={() => void handleFindNearMe()}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            Find Hospitals Near Me
          </button>
        </div>

        {searchCenter && (
          <div
            role="status"
            className={`flex flex-wrap items-center justify-between gap-2 rounded border px-3 py-2 text-xs ${
              searchCenter.kind === 'device_gps'
                ? 'border-blue-200 bg-blue-50 text-blue-950'
                : 'border-indigo-200 bg-white text-indigo-950'
            }`}
          >
            <span>
              <strong>
                {searchCenter.kind === 'device_gps'
                  ? 'Current GPS location detected:'
                  : 'Searched location:'}
              </strong>{' '}
              {searchCenter.label} ({searchCenter.latitude.toFixed(5)},{' '}
              {searchCenter.longitude.toFixed(5)})
              {searchCenter.kind === 'device_gps' && typeof searchCenter.accuracy_meters === 'number'
                ? ` ±${Math.round(searchCenter.accuracy_meters)} m`
                : ''}
            </span>
            <span>Radius: {searchRadiusMeters / 1000} km</span>
          </div>
        )}

        {permissionDenied && (
          <div role="alert" className="rounded border border-rose-300 bg-rose-50 p-3 text-xs text-rose-900">
            <strong>Location permission denied.</strong> Please enable browser location access to
            use &ldquo;Find Hospitals Near Me&rdquo;, or search any place name above instead.
          </div>
        )}

        {discoveryError && !permissionDenied && (
          <div role="alert" className="rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950">
            {discoveryError}
          </div>
        )}

        {unmappedPlaceMessage && (
          <p className="rounded border border-slate-200 bg-white p-3 text-xs text-slate-700">
            {unmappedPlaceMessage}
          </p>
        )}

        {hasSearched && !discoveryLoading && discoveredResults.length === 0 && !discoveryError && !unmappedPlaceMessage && (
          <p className="rounded border border-slate-200 bg-white p-3 text-xs text-slate-700">
            No named hospitals or clinics were found within {searchRadiusMeters / 1000} km on
            OpenStreetMap. Try widening the radius, searching another locality, or clicking on the
            map below.
          </p>
        )}

        {discoveredResults.length > 0 && (
          <div className="space-y-2">
            <div className="text-xs font-semibold text-slate-800">
              Hospitals Found ({discoveredResults.length} within {searchRadiusMeters / 1000} km)
            </div>
            <ul className="max-h-72 space-y-2 overflow-y-auto pr-1">
              {discoveredResults.map((item, idx) => {
                const isSelected =
                  parsedLat !== null &&
                  parsedLon !== null &&
                  Math.abs(parsedLat - item.latitude) < 1e-5 &&
                  Math.abs(parsedLon - item.longitude) < 1e-5;
                return (
                  <li
                    key={`${item.latitude}-${item.longitude}-${idx}`}
                    className={`rounded-md border p-3 text-xs transition ${
                      isSelected
                        ? 'border-emerald-600 bg-white ring-2 ring-emerald-200'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <strong className="text-sm text-slate-900">{item.hospital_name}</strong>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] capitalize text-slate-700">
                            {item.facility_type}
                          </span>
                          <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-medium text-emerald-900">
                            {formatDistance(item.distance_meters, searchCenter?.kind)}
                          </span>
                          {item.emergency === 'yes' && (
                            <span className="rounded bg-rose-100 px-1.5 py-0.5 font-medium text-rose-900">
                              Emergency
                            </span>
                          )}
                        </div>
                        <p className="text-slate-600">
                          {item.address || 'Full street address unavailable on OpenStreetMap'}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Coordinates: {item.latitude.toFixed(5)}, {item.longitude.toFixed(5)}
                        </p>
                        <div className="flex flex-wrap gap-3 text-slate-700">
                          {item.phone && (
                            <a href={`tel:${item.phone}`} className="underline hover:text-emerald-800">
                              Phone: {item.phone}
                            </a>
                          )}
                          {item.website && (
                            <a
                              href={item.website}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="underline hover:text-emerald-800"
                            >
                              Website
                            </a>
                          )}
                          {item.opening_hours && <span>Hours: {item.opening_hours}</span>}
                          {!item.phone && !item.website && !item.opening_hours && (
                            <span className="text-slate-500">No contact details listed</span>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => populateFormFromResult(item)}
                          className="rounded border border-emerald-700 bg-white px-3 py-1.5 font-medium text-emerald-800 hover:bg-emerald-50"
                        >
                          {isSelected ? 'Selected in Form' : 'Select in Form'}
                        </button>
                        <button
                          type="button"
                          disabled={submitting}
                          onClick={() => void handleSaveDiscoveredHospital(item)}
                          className="rounded bg-emerald-700 px-3 py-1.5 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                        >
                          Save Hospital
                        </button>
                        <a
                          href={item.directions_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="rounded border border-slate-300 px-2.5 py-1.5 font-medium text-slate-800 hover:bg-slate-100"
                        >
                          Directions
                        </a>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>

      {/* Direct Nominatim hospital name search (preserved) */}
      <div className="mt-4 space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3">
        <label htmlFor="hospital-search-input" className="block text-xs font-medium text-slate-800">
          Or look up a specific hospital directly by name
        </label>
        <div className="flex flex-wrap gap-2">
          <input
            id="hospital-search-input"
            type="search"
            value={directQuery}
            onChange={(e) => setDirectQuery(e.target.value)}
            placeholder="e.g. KMCH Coimbatore or Apollo Chennai"
            className="min-w-[200px] flex-1 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900"
          />
          <button
            type="button"
            disabled={directSearching}
            onClick={() => void handleDirectSearch()}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {directSearching ? 'Searching…' : 'Lookup Name'}
          </button>
        </div>
        {directSearchError && <p className="text-xs text-rose-800">{directSearchError}</p>}
        {directResults.length > 0 && (
          <ul className="max-h-48 space-y-1 overflow-y-auto pt-1">
            {directResults.map((item, idx) => (
              <li key={`${item.latitude}-${item.longitude}-${idx}`}>
                <button
                  type="button"
                  onClick={() => handleSelectCandidate(item)}
                  className="w-full rounded border border-slate-200 bg-white p-2 text-left text-xs hover:bg-emerald-50"
                >
                  <strong className="text-slate-900">{item.hospital_name}</strong>
                  <span className="block truncate text-slate-600">{item.address}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {(validationError || errorMessage) && (
        <div role="alert" className="mt-3 rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          {validationError || errorMessage}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="hospital-name-input" className="block text-sm font-medium text-slate-900">
              Hospital name <span className="text-rose-700">*</span>
            </label>
            <input
              id="hospital-name-input"
              type="text"
              required
              maxLength={160}
              value={hospitalName}
              onChange={(e) => setHospitalName(e.target.value)}
              placeholder="e.g. ABC Hospital"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>

          <div>
            <label htmlFor="hospital-reminder-select" className="block text-sm font-medium text-slate-900">
              Associated follow-up appointment (optional)
            </label>
            <select
              id="hospital-reminder-select"
              value={linkedReminderId}
              onChange={(e) => setLinkedReminderId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="">None selected</option>
              {reminders.map((rem) => (
                <option key={rem.id} value={rem.id}>
                  {rem.title} ({new Date(rem.due_at).toLocaleDateString('en-IN')})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="hospital-address-input" className="block text-sm font-medium text-slate-900">
            Hospital address (optional)
          </label>
          <input
            id="hospital-address-input"
            type="text"
            maxLength={500}
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="Street, city, PIN code"
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="hospital-lat-input" className="block text-sm font-medium text-slate-900">
              Latitude <span className="text-rose-700">*</span>
            </label>
            <input
              id="hospital-lat-input"
              type="number"
              step="any"
              required
              value={latInput}
              onChange={(e) => setLatInput(e.target.value)}
              placeholder="e.g. 11.0168"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="hospital-lon-input" className="block text-sm font-medium text-slate-900">
              Longitude <span className="text-rose-700">*</span>
            </label>
            <input
              id="hospital-lon-input"
              type="number"
              step="any"
              required
              value={lonInput}
              onChange={(e) => setLonInput(e.target.value)}
              placeholder="e.g. 76.9688"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
        </div>

        <HospitalMapPicker
          latitude={parsedLat !== null && Number.isFinite(parsedLat) ? parsedLat : null}
          longitude={parsedLon !== null && Number.isFinite(parsedLon) ? parsedLon : null}
          radiusMeters={Number.isFinite(radiusMeters) ? radiusMeters : 500}
          searchCenter={searchCenter}
          searchRadiusMeters={searchCenter ? searchRadiusMeters : null}
          nearbyHospitals={discoveredResults}
          onSelectNearbyHospital={populateFormFromResult}
          onSelectCoordinates={(lat, lon) => {
            setLatInput(String(lat));
            setLonInput(String(lon));
          }}
        />

        <fieldset className="space-y-2">
          <legend className="block text-sm font-medium text-slate-900">Geofence radius</legend>
          <div className="flex flex-wrap gap-2">
            {PRESET_RADII.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => {
                  setRadiusMode('preset');
                  setRadiusMeters(r);
                }}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium ${
                  radiusMode === 'preset' && radiusMeters === r
                    ? 'border-emerald-700 bg-emerald-700 text-white'
                    : 'border-slate-300 bg-white text-slate-800 hover:bg-slate-100'
                }`}
              >
                {r >= 1000 ? `${r / 1000} km` : `${r} m`}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setRadiusMode('custom')}
              className={`rounded-md border px-3 py-1.5 text-xs font-medium ${
                radiusMode === 'custom'
                  ? 'border-emerald-700 bg-emerald-700 text-white'
                  : 'border-slate-300 bg-white text-slate-800 hover:bg-slate-100'
              }`}
            >
              Custom
            </button>
          </div>

          {radiusMode === 'custom' && (
            <div className="pt-1">
              <label htmlFor="custom-radius-input" className="block text-xs font-medium text-slate-700">
                Custom radius (100 to 10,000 metres)
              </label>
              <input
                id="custom-radius-input"
                type="number"
                min={100}
                max={10000}
                value={radiusMeters}
                onChange={(e) => setRadiusMeters(Number(e.target.value))}
                className="mt-1 w-40 rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900"
              />
            </div>
          )}
        </fieldset>

        <label className="flex items-center gap-2 text-sm text-slate-900">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
            className="h-4 w-4 rounded border-slate-400"
          />
          <span>Enable proximity reminders for this hospital</span>
        </label>

        <button
          type="submit"
          disabled={submitting}
          className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
        >
          {submitting
            ? 'Saving…'
            : editingHospital
              ? 'Save Hospital Changes'
              : 'Save Hospital Location'}
        </button>
      </form>
    </section>
  );
};
