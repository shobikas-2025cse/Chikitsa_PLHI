import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import type { NearbyHospitalResult } from '../../types/hospitalLocations';

export interface SearchCenterPoint {
  kind: 'searched_place' | 'device_gps';
  label?: string;
  latitude: number;
  longitude: number;
  accuracy_meters?: number;
}

interface HospitalMapPickerProps {
  latitude: number | null;
  longitude: number | null;
  radiusMeters: number;
  searchCenter?: SearchCenterPoint | null;
  searchRadiusMeters?: number | null;
  nearbyHospitals?: NearbyHospitalResult[];
  onSelectCoordinates: (lat: number, lon: number) => void;
  onSelectNearbyHospital?: (hospital: NearbyHospitalResult) => void;
}

const INDIA_DEFAULT_CENTER: [number, number] = [20.5937, 78.9629];

export const HospitalMapPicker: React.FC<HospitalMapPickerProps> = ({
  latitude,
  longitude,
  radiusMeters,
  searchCenter = null,
  searchRadiusMeters = null,
  nearbyHospitals = [],
  onSelectCoordinates,
  onSelectNearbyHospital,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const selectedMarkerRef = useRef<L.CircleMarker | null>(null);
  const selectedCircleRef = useRef<L.Circle | null>(null);
  const centerLayerRef = useRef<L.LayerGroup | null>(null);
  const nearbyLayerRef = useRef<L.LayerGroup | null>(null);

  const onSelectRef = useRef(onSelectCoordinates);
  onSelectRef.current = onSelectCoordinates;
  const onSelectNearbyRef = useRef(onSelectNearbyHospital);
  onSelectNearbyRef.current = onSelectNearbyHospital;

  useEffect(() => {
    const el = containerRef.current;
    if (!el || mapRef.current) return;

    try {
      const initialCenter: [number, number] =
        latitude !== null && longitude !== null
          ? [latitude, longitude]
          : searchCenter
            ? [searchCenter.latitude, searchCenter.longitude]
            : INDIA_DEFAULT_CENTER;
      const initialZoom = latitude !== null || searchCenter ? 13 : 5;

      const map = L.map(el).setView(initialCenter, initialZoom);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19,
      }).addTo(map);

      centerLayerRef.current = L.layerGroup().addTo(map);
      nearbyLayerRef.current = L.layerGroup().addTo(map);

      map.on('click', (event: L.LeafletMouseEvent) => {
        onSelectRef.current(
          Number(event.latlng.lat.toFixed(6)),
          Number(event.latlng.lng.toFixed(6)),
        );
      });

      mapRef.current = map;
    } catch {
      // Headless environments (e.g. jsdom) lack canvas/layout measurements
    }

    return () => {
      if (mapRef.current) {
        try {
          mapRef.current.remove();
        } catch {
          // Ignore Leaflet DOM teardown errors in headless jsdom
        }
        mapRef.current = null;
        selectedMarkerRef.current = null;
        selectedCircleRef.current = null;
        centerLayerRef.current = null;
        nearbyLayerRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Render searched area center or device GPS location indicator + search radius ring
  useEffect(() => {
    const map = mapRef.current;
    const centerLayer = centerLayerRef.current;
    if (!map || !centerLayer) return;

    try {
      centerLayer.clearLayers();
      if (
        searchCenter &&
        Number.isFinite(searchCenter.latitude) &&
        Number.isFinite(searchCenter.longitude)
      ) {
        const pos: [number, number] = [searchCenter.latitude, searchCenter.longitude];
        const isDevice = searchCenter.kind === 'device_gps';
        if (searchRadiusMeters && Number.isFinite(searchRadiusMeters)) {
          L.circle(pos, {
            radius: searchRadiusMeters,
            color: isDevice ? '#475569' : '#4f46e5',
            weight: 1,
            dashArray: '4 4',
            fillColor: isDevice ? '#94a3b8' : '#818cf8',
            fillOpacity: 0.06,
          }).addTo(centerLayer);
        }
        if (isDevice && searchCenter.accuracy_meters && searchCenter.accuracy_meters > 0) {
          L.circle(pos, {
            radius: Math.min(searchCenter.accuracy_meters, 500),
            color: '#2563eb',
            weight: 1,
            fillColor: '#60a5fa',
            fillOpacity: 0.15,
          }).addTo(centerLayer);
        }
        L.circleMarker(pos, {
          radius: 7,
          color: isDevice ? '#1d4ed8' : '#4338ca',
          weight: 2,
          fillColor: isDevice ? '#3b82f6' : '#6366f1',
          fillOpacity: 1,
        })
          .bindTooltip(
            searchCenter.label || (isDevice ? 'Your current location' : 'Searched place'),
            { direction: 'top' },
          )
          .addTo(centerLayer);

        if (latitude === null || longitude === null) {
          map.setView(pos, 13);
        }
      }
    } catch {
      // Headless jsdom lacks SVG/Canvas renderer measurements
    }
  }, [searchCenter, searchRadiusMeters, latitude, longitude]);

  // Render nearby OpenStreetMap hospitals as interactive markers
  useEffect(() => {
    const map = mapRef.current;
    const nearbyLayer = nearbyLayerRef.current;
    if (!map || !nearbyLayer) return;

    try {
      nearbyLayer.clearLayers();
      if (nearbyHospitals.length === 0) return;

      const boundsPoints: [number, number][] = [];
      if (searchCenter) {
        boundsPoints.push([searchCenter.latitude, searchCenter.longitude]);
      }

      for (const h of nearbyHospitals) {
        const pos: [number, number] = [h.latitude, h.longitude];
        boundsPoints.push(pos);
        const isSelected =
          latitude !== null &&
          longitude !== null &&
          Math.abs(latitude - h.latitude) < 1e-5 &&
          Math.abs(longitude - h.longitude) < 1e-5;

        const marker = L.circleMarker(pos, {
          radius: isSelected ? 9 : 7,
          color: isSelected ? '#047857' : '#0f766e',
          weight: 2,
          fillColor: isSelected ? '#10b981' : '#14b8a6',
          fillOpacity: 0.9,
        });

        const distLabel =
          h.distance_meters >= 1000
            ? `${(h.distance_meters / 1000).toFixed(1)} km`
            : `${h.distance_meters} m`;
        marker.bindTooltip(`${h.hospital_name} (${distLabel})`, { direction: 'top' });
        marker.on('click', (event: L.LeafletMouseEvent) => {
          L.DomEvent.stopPropagation(event);
          if (onSelectNearbyRef.current) {
            onSelectNearbyRef.current(h);
          } else {
            onSelectRef.current(h.latitude, h.longitude);
          }
        });
        marker.addTo(nearbyLayer);
      }

      if (boundsPoints.length >= 2 && latitude === null) {
        map.fitBounds(L.latLngBounds(boundsPoints), { padding: [24, 24], maxZoom: 15 });
      }
    } catch {
      // Headless jsdom lacks SVG/Canvas renderer measurements
    }
  }, [nearbyHospitals, searchCenter, latitude, longitude]);

  // Render selected hospital marker + geofence radius circle
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    try {
      if (selectedMarkerRef.current) {
        selectedMarkerRef.current.remove();
        selectedMarkerRef.current = null;
      }
      if (selectedCircleRef.current) {
        selectedCircleRef.current.remove();
        selectedCircleRef.current = null;
      }

      if (latitude !== null && longitude !== null && Number.isFinite(latitude) && Number.isFinite(longitude)) {
        const pos: [number, number] = [latitude, longitude];
        selectedMarkerRef.current = L.circleMarker(pos, {
          radius: 9,
          color: '#047857',
          weight: 2,
          fillColor: '#10b981',
          fillOpacity: 0.95,
        })
          .bindTooltip('Selected hospital geofence center', { direction: 'top' })
          .addTo(map);
        selectedCircleRef.current = L.circle(pos, {
          radius: radiusMeters,
          color: '#047857',
          fillColor: '#10b981',
          fillOpacity: 0.16,
        }).addTo(map);
        map.setView(pos, Math.max(map.getZoom(), 14));
      }
    } catch {
      // Headless jsdom lacks SVG/Canvas renderer measurements
    }
  }, [latitude, longitude, radiusMeters]);

  return (
    <div className="space-y-2">
      <div
        ref={containerRef}
        aria-label="Interactive hospital location map"
        className="h-72 w-full rounded-md border border-slate-300 bg-slate-100"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
        <span>
          Click a hospital marker or anywhere on the map to set hospital coordinates ({radiusMeters} m geofence).
        </span>
        <div className="flex flex-wrap items-center gap-3">
          {searchCenter && (
            <span className="inline-flex items-center gap-1">
              <span
                className={`inline-block h-2.5 w-2.5 rounded-full ${
                  searchCenter.kind === 'device_gps' ? 'bg-blue-500' : 'bg-indigo-500'
                }`}
                aria-hidden="true"
              />
              {searchCenter.kind === 'device_gps' ? 'Your GPS location' : 'Searched area'}
            </span>
          )}
          {nearbyHospitals.length > 0 && (
            <span className="inline-flex items-center gap-1">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-teal-500" aria-hidden="true" />
              Hospitals found ({nearbyHospitals.length})
            </span>
          )}
          {latitude !== null && longitude !== null && (
            <span className="inline-flex items-center gap-1">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-500" aria-hidden="true" />
              Selected hospital
            </span>
          )}
        </div>
      </div>
    </div>
  );
};
