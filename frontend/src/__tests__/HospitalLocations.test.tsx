import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { HospitalLocationRemindersPage } from '../pages/HospitalLocationRemindersPage';
import { hospitalLocationsApi } from '../services/hospitalLocationsApi';

vi.mock('../services/hospitalLocationsApi', () => ({
  hospitalLocationsApi: {
    searchHospitals: vi.fn(),
    searchHospitalsByPlace: vi.fn(),
    searchNearbyHospitals: vi.fn(),
    listHospitals: vi.fn(),
    createHospital: vi.fn(),
    updateHospital: vi.fn(),
    deleteHospital: vi.fn(),
    listReminders: vi.fn(),
    getSettings: vi.fn(),
    enableLocationReminders: vi.fn(),
    disableLocationReminders: vi.fn(),
    updatePreferences: vi.fn(),
    getVapidPublicKey: vi.fn(),
    subscribePush: vi.fn(),
    unsubscribePush: vi.fn(),
    checkPositionEntry: vi.fn(),
    listEvents: vi.fn(),
  },
}));

const mockedApi = vi.mocked(hospitalLocationsApi);

describe('HospitalLocationRemindersPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.listHospitals.mockResolvedValue([
      {
        id: 'hosp-1',
        hospital_name: 'ABC Hospital',
        address: 'Chennai',
        latitude: 13.0827,
        longitude: 80.2707,
        radius_meters: 500,
        linked_reminder_id: 'rem-1',
        linked_reminder_title: 'Follow-up Visit',
        enabled: true,
        inside_geofence: false,
        last_entered_at: null,
        last_exited_at: null,
        last_notified_at: null,
        created_at: '2026-12-09T09:00:00Z',
        updated_at: '2026-12-09T09:00:00Z',
      },
    ]);
    mockedApi.listReminders.mockResolvedValue({
      items: [{ id: 'rem-1', title: 'Follow-up Visit', due_at: '2026-12-15T10:00:00Z', status: 'active' }],
      total: 1,
    });
    mockedApi.getSettings.mockResolvedValue({
      location_reminders_enabled: false,
      consent_granted_at: null,
      consent_revoked_at: null,
      cooldown_minutes: 180,
      notify_on_arrival: true,
      notify_doctor_brief: true,
      notify_upcoming_appointment: true,
      has_active_push_subscription: false,
    });
    mockedApi.enableLocationReminders.mockResolvedValue({
      location_reminders_enabled: true,
      consent_granted_at: '2026-12-09T10:00:00Z',
      consent_revoked_at: null,
      cooldown_minutes: 180,
      notify_on_arrival: true,
      notify_doctor_brief: true,
      notify_upcoming_appointment: true,
      has_active_push_subscription: false,
    });
    mockedApi.listEvents.mockResolvedValue({ items: [], total: 0 });
    mockedApi.getVapidPublicKey.mockResolvedValue({ configured: true, public_key: 'BPublicKey' });
  });

  it('displays consent panel, saved hospital with appointment link, and deletes after confirmation', async () => {
    const user = userEvent.setup();
    mockedApi.deleteHospital.mockResolvedValue({ deleted: true });

    render(<HospitalLocationRemindersPage />);

    await waitFor(() => expect(screen.getByText('ABC Hospital')).toBeInTheDocument());
    expect(screen.getByText(/Follow-up Visit/i, { selector: 'strong' })).toBeInTheDocument();
    expect(screen.getByText(/web browsers cannot reliably detect GPS geofence entry while completely closed/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /consent & enable location reminders/i }));
    await waitFor(() => expect(mockedApi.enableLocationReminders).toHaveBeenCalledTimes(1));

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(screen.getByRole('button', { name: /confirm delete/i }));
    await waitFor(() => expect(mockedApi.deleteHospital).toHaveBeenCalledWith('hosp-1'));
  });

  it('finds nearby hospitals when location permission is granted, fills form on selection, and saves', async () => {
    const user = userEvent.setup();
    const originalGeo = navigator.geolocation;
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn((success: PositionCallback) =>
          success({
            coords: {
              latitude: 13.0827,
              longitude: 80.2707,
              accuracy: 15,
            } as GeolocationCoordinates,
            timestamp: Date.now(),
          } as GeolocationPosition),
        ),
        watchPosition: vi.fn(() => 1),
        clearWatch: vi.fn(),
      },
    });

    mockedApi.searchNearbyHospitals.mockResolvedValue({
      radius_meters: 5000,
      count: 1,
      results: [
        {
          hospital_name: 'City Care Hospital',
          address: '45 Anna Salai, Chennai',
          latitude: 13.084,
          longitude: 80.2712,
          distance_meters: 154,
          facility_type: 'hospital',
          phone: '+91 44 1234 5678',
          website: 'https://citycare.example.in',
          emergency: 'yes',
          opening_hours: '24/7',
          directions_url: 'https://www.openstreetmap.org/directions?from=13.082700,80.270700&to=13.084000,80.271200&route=car',
          source: 'openstreetmap_overpass',
        },
      ],
    });
    mockedApi.createHospital.mockResolvedValue({
      id: 'hosp-new',
      hospital_name: 'City Care Hospital',
      address: '45 Anna Salai, Chennai',
      latitude: 13.084,
      longitude: 80.2712,
      radius_meters: 500,
      linked_reminder_id: null,
      linked_reminder_title: null,
      enabled: true,
      inside_geofence: false,
      last_entered_at: null,
      last_exited_at: null,
      last_notified_at: null,
      created_at: '2026-12-09T10:00:00Z',
      updated_at: '2026-12-09T10:00:00Z',
    });

    try {
      render(<HospitalLocationRemindersPage />);
      await waitFor(() => expect(screen.getByText('ABC Hospital')).toBeInTheDocument());

      await user.click(screen.getByRole('button', { name: /find hospitals near me/i }));
      await waitFor(() => expect(screen.getByText('City Care Hospital')).toBeInTheDocument());
      expect(screen.getByText('154 m away')).toBeInTheDocument();
      expect(screen.getByRole('link', { name: /directions/i })).toHaveAttribute(
        'href',
        expect.stringContaining('openstreetmap.org/directions'),
      );

      await user.click(screen.getByRole('button', { name: /select in form/i }));
      expect(screen.getByLabelText(/hospital name/i)).toHaveValue('City Care Hospital');
      expect(screen.getByLabelText(/hospital address/i)).toHaveValue('45 Anna Salai, Chennai');
      expect(screen.getByLabelText(/latitude/i)).toHaveValue(13.084);
      expect(screen.getByLabelText(/longitude/i)).toHaveValue(80.2712);

      await user.click(screen.getByRole('button', { name: /save hospital location/i }));
      await waitFor(() =>
        expect(mockedApi.createHospital).toHaveBeenCalledWith(
          expect.objectContaining({
            hospital_name: 'City Care Hospital',
            latitude: 13.084,
            longitude: 80.2712,
            radius_meters: 500,
          }),
        ),
      );
    } finally {
      Object.defineProperty(navigator, 'geolocation', { configurable: true, value: originalGeo });
    }
  });

  it('handles location and notification permission denial gracefully', async () => {
    const user = userEvent.setup();
    const originalGeo = navigator.geolocation;
    const originalNotif = globalThis.Notification;

    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn((_ok: PositionCallback, errCb?: PositionErrorCallback) =>
          errCb?.({
            code: 1,
            PERMISSION_DENIED: 1,
            POSITION_UNAVAILABLE: 2,
            TIMEOUT: 3,
            message: 'User denied Geolocation',
          } as GeolocationPositionError),
        ),
      },
    });
    mockedApi.getVapidPublicKey.mockResolvedValue({ configured: false, public_key: '' });
    Object.defineProperty(globalThis, 'Notification', {
      configurable: true,
      value: {
        permission: 'default',
        requestPermission: vi.fn(async () => {
          (globalThis.Notification as unknown as { permission: NotificationPermission }).permission =
            'denied';
          return 'denied' as NotificationPermission;
        }),
      },
    });

    try {
      render(<HospitalLocationRemindersPage />);
      await waitFor(() => expect(screen.getByText('ABC Hospital')).toBeInTheDocument());

      await user.click(screen.getByRole('button', { name: /find hospitals near me/i }));
      await waitFor(() => expect(screen.getByText(/location permission denied/i)).toBeInTheDocument());

      await user.click(
        screen.getByRole('button', { name: /enable browser notifications/i }),
      );
      await waitFor(() =>
        expect(screen.getByText(/browser notification permission is denied/i)).toBeInTheDocument(),
      );
    } finally {
      Object.defineProperty(navigator, 'geolocation', { configurable: true, value: originalGeo });
      Object.defineProperty(globalThis, 'Notification', { configurable: true, value: originalNotif });
    }
  });

  it('searches hospitals by place name without invoking GPS, populates form, and saves directly', async () => {
    const user = userEvent.setup();
    const originalGeo = navigator.geolocation;
    const getPosSpy = vi.fn();
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition: getPosSpy, watchPosition: vi.fn(() => 1), clearWatch: vi.fn() },
    });

    mockedApi.searchHospitalsByPlace.mockResolvedValue({
      query: 'Gandhipuram Coimbatore',
      radius_meters: 5000,
      resolved_place: {
        display_name: 'Gandhipuram, Coimbatore, Tamil Nadu, India',
        latitude: 11.0183,
        longitude: 76.9725,
      },
      count: 1,
      results: [
        {
          hospital_name: 'Gandhipuram Care Hospital',
          address: 'Cross Cut Road, Gandhipuram, Coimbatore',
          latitude: 11.0168,
          longitude: 76.9688,
          distance_meters: 420,
          facility_type: 'hospital',
          phone: '+91 422 222 1000',
          website: null,
          emergency: 'yes',
          opening_hours: '24/7',
          directions_url: 'https://www.openstreetmap.org/directions?from=11.018300,76.972500&to=11.016800,76.968800&route=car',
          source: 'openstreetmap_overpass',
        },
      ],
    });
    mockedApi.createHospital.mockResolvedValue({
      id: 'hosp-place-1',
      hospital_name: 'Gandhipuram Care Hospital',
      address: 'Cross Cut Road, Gandhipuram, Coimbatore',
      latitude: 11.0168,
      longitude: 76.9688,
      radius_meters: 500,
      linked_reminder_id: null,
      linked_reminder_title: null,
      enabled: true,
      inside_geofence: false,
      last_entered_at: null,
      last_exited_at: null,
      last_notified_at: null,
      created_at: '2026-12-09T10:00:00Z',
      updated_at: '2026-12-09T10:00:00Z',
    });

    try {
      render(<HospitalLocationRemindersPage />);
      await waitFor(() => expect(screen.getByText('ABC Hospital')).toBeInTheDocument());

      await user.type(screen.getByLabelText(/city, area, locality, pin code/i), 'Gandhipuram Coimbatore');
      await user.click(screen.getByRole('button', { name: /search area/i }));

      await waitFor(() => expect(screen.getByText('Gandhipuram Care Hospital')).toBeInTheDocument());
      expect(getPosSpy).not.toHaveBeenCalled();
      expect(screen.getByText('420 m from searched location')).toBeInTheDocument();
      expect(screen.getByText(/11\.01680, 76\.96880/)).toBeInTheDocument();

      await user.click(screen.getByRole('button', { name: 'Save Hospital' }));
      await waitFor(() =>
        expect(mockedApi.createHospital).toHaveBeenCalledWith(
          expect.objectContaining({
            hospital_name: 'Gandhipuram Care Hospital',
            address: 'Cross Cut Road, Gandhipuram, Coimbatore',
            latitude: 11.0168,
            longitude: 76.9688,
            radius_meters: 500,
          }),
        ),
      );
    } finally {
      Object.defineProperty(navigator, 'geolocation', { configurable: true, value: originalGeo });
    }
  });
});
