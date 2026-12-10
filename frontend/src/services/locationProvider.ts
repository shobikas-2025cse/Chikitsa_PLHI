/**
 * Platform-abstracted geolocation & notification service.
 *
 * Web implementation uses the browser Geolocation API (active while the tab is open)
 * plus Service Worker + Push API for server-delivered notifications.
 *
 * Future Native Mobile Readiness (Android/iOS):
 * Implement NativeGeofenceProvider via Capacitor (e.g. Android GeofencingClient /
 * iOS CLLocationManager region monitoring) calling the exact same backend
 * /api/location-events/entry and /api/notifications/subscribe APIs.
 * Browser polling is NOT equivalent to OS-level background geofencing when closed.
 */

export interface DeviceCoordinateReading {
  latitude: number;
  longitude: number;
  accuracy_meters: number;
  recorded_at: string;
}

export type GeolocationPermissionState = 'granted' | 'prompt' | 'denied' | 'unavailable';

export interface NativeGeofenceRegion {
  id: string;
  latitude: number;
  longitude: number;
  radiusMeters: number;
}

export interface LocationMonitoringProvider {
  readonly kind: 'web_foreground' | 'native_geofence';
  getPermissionStatus(): Promise<GeolocationPermissionState>;
  getCurrentPositionOnce(): Promise<DeviceCoordinateReading>;
  startMonitoring(
    onReading: (reading: DeviceCoordinateReading) => void,
    onError: (reason: string) => void,
  ): () => void;
  syncNativeRegions?(regions: NativeGeofenceRegion[]): Promise<void>;
}

export class GeolocationError extends Error {
  readonly code: 'permission_denied' | 'unavailable' | 'timeout';
  constructor(code: 'permission_denied' | 'unavailable' | 'timeout', message: string) {
    super(message);
    this.code = code;
  }
}

export class WebGeolocationProvider implements LocationMonitoringProvider {
  readonly kind = 'web_foreground' as const;

  async getPermissionStatus(): Promise<GeolocationPermissionState> {
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      return 'unavailable';
    }
    if ('permissions' in navigator && typeof navigator.permissions.query === 'function') {
      try {
        const res = await navigator.permissions.query({ name: 'geolocation' });
        return res.state as GeolocationPermissionState;
      } catch {
        return 'prompt';
      }
    }
    return 'prompt';
  }

  getCurrentPositionOnce(): Promise<DeviceCoordinateReading> {
    return new Promise((resolve, reject) => {
      if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
        reject(new GeolocationError('unavailable', 'Geolocation is unavailable in this browser.'));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          resolve({
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy_meters: pos.coords.accuracy,
            recorded_at: new Date(pos.timestamp || Date.now()).toISOString(),
          });
        },
        (err) => {
          if (err.code === err.PERMISSION_DENIED) {
            reject(
              new GeolocationError(
                'permission_denied',
                'Location permission was denied. Allow location access in browser settings or search hospitals manually below.',
              ),
            );
          } else if (err.code === err.POSITION_UNAVAILABLE) {
            reject(new GeolocationError('unavailable', 'Current device location is unavailable.'));
          } else {
            reject(new GeolocationError('timeout', 'Timed out while trying to get your current location.'));
          }
        },
        {
          enableHighAccuracy: true,
          maximumAge: 30000,
          timeout: 15000,
        },
      );
    });
  }

  startMonitoring(
    onReading: (reading: DeviceCoordinateReading) => void,
    onError: (reason: string) => void,
  ): () => void {
    if (typeof navigator === 'undefined' || !('geolocation' in navigator)) {
      onError('Geolocation is unavailable in this browser.');
      return () => {};
    }

    const watchId = navigator.geolocation.watchPosition(
      (pos) => {
        onReading({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_meters: pos.coords.accuracy,
          recorded_at: new Date(pos.timestamp).toISOString(),
        });
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          onError('Location permission denied by browser.');
        } else if (err.code === err.POSITION_UNAVAILABLE) {
          onError('Device location is temporarily unavailable.');
        } else {
          onError('Timed out while reading device location.');
        }
      },
      {
        enableHighAccuracy: true,
        maximumAge: 30000,
        timeout: 15000,
      },
    );

    return () => {
      navigator.geolocation.clearWatch(watchId);
    };
  }
}

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export async function registerServiceWorkerAndSubscribePush(vapidPublicKey: string): Promise<{
  endpoint: string;
  keys: { p256dh: string; auth: string };
}> {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
    throw new Error('Web Push is not supported in this browser.');
  }
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') {
    throw new Error('Browser notification permission was not granted.');
  }

  const registration = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;

  const existing = await registration.pushManager.getSubscription();
  const sub =
    existing ??
    (await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(vapidPublicKey) as BufferSource,
    }));

  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) {
    throw new Error('Browser push subscription did not return encryption keys.');
  }
  return {
    endpoint: json.endpoint,
    keys: {
      p256dh: json.keys.p256dh,
      auth: json.keys.auth,
    },
  };
}

export async function requestBrowserNotificationPermission(): Promise<NotificationPermission | 'unsupported'> {
  if (typeof Notification === 'undefined') {
    return 'unsupported';
  }
  const permission = await Notification.requestPermission();
  if (permission === 'granted' && 'serviceWorker' in navigator) {
    try {
      await navigator.serviceWorker.register('/sw.js');
    } catch {
      // Fallback to direct Notification API when service worker registration fails on localhost/dev
    }
  }
  return permission;
}

export async function showLocalBrowserNotification(title: string, body: string): Promise<boolean> {
  if (typeof Notification === 'undefined' || Notification.permission !== 'granted') {
    return false;
  }
  try {
    if ('serviceWorker' in navigator) {
      const reg = await navigator.serviceWorker.getRegistration('/sw.js');
      if (reg && typeof reg.showNotification === 'function') {
        await reg.showNotification(title, {
          body,
          tag: 'chikitsa-hospital-proximity',
          renotify: true,
        } as NotificationOptions);
        return true;
      }
    }
    new Notification(title, { body, tag: 'chikitsa-hospital-proximity' });
    return true;
  } catch {
    return false;
  }
}
