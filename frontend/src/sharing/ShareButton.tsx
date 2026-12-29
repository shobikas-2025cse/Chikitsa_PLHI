import { useEffect, useRef, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import {
  Check,
  Clock3,
  Copy,
  ExternalLink,
  Link2,
  QrCode,
  ShieldCheck,
  X,
} from 'lucide-react';
import { apiClient } from '../services/apiClient';
import { formatRelationshipLabel } from '../modules/health-intelligence/context/ActiveProfileContext';
import type { FamilyProfile } from '../modules/health-intelligence/types/health.types';
import {
  labels,
  deadline,
  remaining,
  localTime,
  primary,
  subtle,
  type Category,
  type Original,
  type Timing,
} from './shared';

type Session = {
  id: string;
  created_at: string;
  expires_at: string;
  patient_name: string;
  permissions: Category[];
  access_count: number;
  last_accessed_at: string | null;
  revoked_at: string | null;
};
type LinkState = Timing &
  Pick<Session, 'id' | 'permissions'> & { url: string; end: number };
type Options = { permissions: Category[]; documents: Original[] };
const base = '/doctor-shares';
const danger =
  'inline-flex items-center justify-center gap-2 rounded-xl bg-red-700 text-white text-sm font-semibold px-4 py-2.5 hover:bg-red-800 disabled:opacity-50';
const warning =
  'Anyone with this QR code or link can view the selected information until the link expires or is revoked.';
const errorText =
  'Sharing is unavailable. Check your connection or ask the administrator to verify the sharing configuration.';

export function ShareButton({ profile }: { profile?: FamilyProfile }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={subtle} onClick={() => setOpen(true)}>
        {profile ? <QrCode size={17} /> : <Link2 size={17} />}
        {profile ? 'Share with Doctor' : 'Manage Shared Access'}
      </button>
      {open && (
        <ShareDialog
          key={profile?.id}
          profile={profile}
          close={() => setOpen(false)}
        />
      )}
    </>
  );
}

function ShareDialog({
  profile,
  close,
}: {
  profile?: FamilyProfile;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const [options, setOptions] = useState<Options>();
  const [selected, setSelected] = useState<Category[]>([]);
  const [files, setFiles] = useState<string[]>([]);
  const [authorized, authorize] = useState(false);
  const [minutes, setMinutes] = useState(120);
  const [link, setLink] = useState<LinkState>();
  const [revoked, setRevoked] = useState(false);
  const [list, setList] = useState<Session[]>();
  const [offset, setOffset] = useState(0);
  const [time, tick] = useState(Date.now);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    const update = () => tick(Date.now());
    const timer = setInterval(update, 1000);
    document.addEventListener('visibilitychange', update);
    return () => {
      modal.close();
      clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, []);
  useEffect(() => {
    let live = true;
    const sent = Date.now();
    apiClient
      .get(profile ? base + '/options/' + profile.id : base)
      .then(({ data }) => {
        if (!live) return;
        if (profile) setOptions(data);
        else {
          setOffset(Date.parse(data.server_time) - sent);
          setList(data.sessions);
        }
      })
      .catch(() => {
        if (live) setError(errorText);
      });
    return () => {
      live = false;
    };
  }, [profile]);
  useEffect(() => {
    if (!link?.url) return;
    const timeout = setTimeout(
      () => {
        setLink((prev) => prev && { ...prev, url: '' });
        setNotice('');
        tick(Date.now());
      },
      Math.max(0, link.end - Date.now()),
    );
    return () => clearTimeout(timeout);
  }, [link]);
  const expired = link && (!link.url || time >= link.end);
  const requiresFiles = selected.includes('documents');
  const canShare =
    authorized && selected.length > 0 && (!requiresFiles || files.length > 0);
  async function generate() {
    if (!profile || !canShare || busy) return;
    setBusy(true);
    setError('');
    try {
      const origin = new URL(
        import.meta.env.VITE_PUBLIC_FRONTEND_URL?.trim() || location.origin,
      );
      if (
        !['https:', 'http:'].includes(origin.protocol) ||
        origin.username ||
        origin.password ||
        origin.pathname !== '/' ||
        origin.search ||
        origin.hash ||
        (import.meta.env.PROD &&
          (origin.protocol !== 'https:' ||
            location.protocol !== 'https:' ||
            !import.meta.env.VITE_API_BASE_URL?.startsWith('https://')))
      )
        throw Error();
      const { data } = await apiClient.post(
        base,
        {
          profile_id: profile.id,
          permissions: selected,
          document_ids: requiresFiles ? files : [],
          duration: minutes,
          authorized,
        },
        { timeout: 120000 },
      );
      setLink({
        id: data.id,
        permissions: data.permissions,
        url: origin.origin + '/doctor-share#' + data.token,
        end: deadline(data),
        expires_at: data.expires_at,
        server_time: data.server_time,
      });
      tick(Date.now());
      dialog.current?.scrollTo(0, 0);
    } catch {
      setError(errorText + ' Check Manage Shared Access before retrying.');
    } finally {
      setBusy(false);
    }
  }
  async function revoke(id: string) {
    if (
      !window.confirm(
        'Revoke this link now? This stops future access. Information already copied or captured cannot be removed.',
      )
    )
      return;
    setBusy(true);
    setError('');
    try {
      await apiClient.post(base + '/' + id + '/revoke');
      if (link) {
        setLink({ ...link, url: '' });
        setRevoked(true);
      }
      setList((prev) =>
        prev?.map((s) =>
          s.id === id ? { ...s, revoked_at: new Date().toISOString() } : s,
        ),
      );
      setNotice('Access successfully revoked');
    } catch {
      setError(
        'Could not confirm revocation. Check Manage Shared Access and try again.',
      );
    } finally {
      setBusy(false);
    }
  }
  async function copy() {
    if (!link?.url || Date.now() >= link.end) return;
    try {
      await navigator.clipboard.writeText(link.url);
      setNotice('Link copied');
    } catch {
      field.current?.select();
      setNotice('Select and copy the highlighted link manually.');
    }
  }
  const duration =
    minutes === 120
      ? '2-Hour'
      : minutes === 60
        ? '1-Hour'
        : minutes + '-Minute';
  return (
    <dialog
      ref={dialog}
      aria-labelledby="share-heading"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
      className="m-auto max-h-[94dvh] w-[min(94vw,32rem)] rounded-3xl border border-[#dce9e4] bg-white text-[#283a35] shadow-2xl backdrop:bg-[#112c27]/55"
    >
      <div className="space-y-4 p-4 text-sm sm:p-6">
        <header className="flex items-start justify-between gap-2">
          <div>
            <h2 id="share-heading" className="text-lg font-bold leading-tight">
              {!profile
                ? 'Manage Shared Access'
                : link
                  ? duration + ' Permissioned Doctor Share Link'
                  : 'Share with Doctor'}
            </h2>
            {profile && (
              <p className="mt-1 break-words text-sm text-[#586e64]">
                {profile.full_name} ·{' '}
                {formatRelationshipLabel(profile.relationship)}
              </p>
            )}
          </div>
          <button
            aria-label="Close"
            disabled={busy}
            className="rounded-full bg-gray-100 p-2"
            onClick={close}
          >
            <X size={17} />
          </button>
        </header>
        {error && (
          <p role="alert" className="text-red-800">
            {error}
          </p>
        )}
        {!profile ? (
          <>
            <p>
              Visits count link openings. Visitor identities are unverified. To
              replace a lost link, revoke it and generate a new QR from the
              profile.
            </p>
            {!list && !error
              ? 'Loading…'
              : !list?.length
                ? 'No shared links.'
                : list.map((s) => {
                    const active =
                      !s.revoked_at && Date.parse(s.expires_at) > time + offset;
                    return (
                      <section
                        key={s.id}
                        className="space-y-2 rounded-xl border border-[#dce9e4] p-4"
                      >
                        <div className="flex justify-between gap-2 font-semibold">
                          <span className="break-all">{s.patient_name}</span>
                          <span>
                            {s.revoked_at
                              ? 'Revoked'
                              : active
                                ? 'Active'
                                : 'Expired'}
                          </span>
                        </div>
                        <p>{s.permissions.map((p) => labels[p]).join(' · ')}</p>
                        <div className="text-xs leading-5">
                          Created {localTime(s.created_at)}
                          <br />
                          Expires {localTime(s.expires_at)}
                          <br />
                          {s.access_count} visits · Last accessed{' '}
                          {localTime(s.last_accessed_at)}
                        </div>
                        {active && (
                          <button
                            disabled={busy}
                            className={danger}
                            onClick={() => revoke(s.id)}
                          >
                            Revoke Link Now
                          </button>
                        )}
                      </section>
                    );
                  })}
          </>
        ) : !link ? (
          options ? (
            <>
              <fieldset className="space-y-2">
                <legend className="mb-2 font-semibold">
                  Choose information to include
                </legend>
                {options.permissions.map((p) => (
                  <div key={p}>
                    <label className="flex items-center gap-3 rounded-xl bg-[#f4f8f6] px-3 py-2.5">
                      <input
                        type="checkbox"
                        className="size-4 accent-[#326e60]"
                        checked={selected.includes(p)}
                        onChange={(e) => {
                          authorize(false);
                          setSelected(
                            e.target.checked
                              ? [...selected, p]
                              : selected.filter((v) => v !== p),
                          );
                        }}
                      />
                      {labels[p]}
                    </label>
                    {p === 'documents' && requiresFiles && (
                      <div className="ml-4 space-y-2 p-2">
                        <p>
                          Originals may reveal names and all printed content.
                          Select up to 20.
                        </p>
                        {options.documents.map((d) => (
                          <label key={d.id} className="flex gap-2 break-all">
                            <input
                              type="checkbox"
                              checked={files.includes(d.id)}
                              disabled={
                                files.length >= 20 && !files.includes(d.id)
                              }
                              onChange={(e) => {
                                authorize(false);
                                setFiles(
                                  e.target.checked
                                    ? [...files, d.id]
                                    : files.filter((v) => v !== d.id),
                                );
                              }}
                            />
                            {d.name} · {d.date || 'Undated'}
                          </label>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </fieldset>
              <label className="flex items-center justify-between font-semibold">
                Access duration
                <select
                  className="rounded-lg border p-2"
                  value={minutes}
                  onChange={(e) => {
                    authorize(false);
                    setMinutes(Number(e.target.value));
                  }}
                >
                  {[15, 30, 60, 120].map((n) => (
                    <option key={n} value={n}>
                      {n < 60
                        ? n + ' minutes'
                        : n === 60
                          ? '1 hour'
                          : '2 hours'}
                    </option>
                  ))}
                </select>
              </label>
              <p className="rounded-xl bg-amber-50 p-3 text-amber-950">
                {warning}
              </p>
              <label className="flex items-start gap-3">
                <input
                  type="checkbox"
                  className="mt-1 accent-[#326e60]"
                  checked={authorized}
                  onChange={(e) => authorize(e.target.checked)}
                />
                I authorize sharing the selected information for this patient.
              </label>
              <button
                className={primary + ' w-full'}
                disabled={busy || !canShare}
                onClick={generate}
              >
                <QrCode size={18} />
                {busy ? 'Generating…' : 'Generate QR Code'}
              </button>
            </>
          ) : (
            !error && 'Loading available information…'
          )
        ) : revoked || expired ? (
          <>
            {!revoked && <p>Sharing link expired</p>}
            <button
              className={primary}
              onClick={() => {
                setLink(undefined);
                setRevoked(false);
                authorize(false);
                setNotice('');
                setError('');
              }}
            >
              Generate New QR Code
            </button>
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#e5f4ed] px-4 py-3 font-semibold text-[#216551]">
              <span className="inline-flex items-center gap-2">
                <Clock3 size={18} />
                Active Read-Only Link
              </span>
              <time className="text-lg tabular-nums">
                {remaining(link.end, time)}
              </time>
            </div>
            <div className="text-center">
              <QRCodeSVG
                title="Temporary doctor share link"
                value={link.url}
                level="M"
                marginSize={4}
                size={252}
                className="mx-auto h-auto max-w-full"
              />
              <p className="text-xs text-[#53685e]">
                Scan on doctor's phone to open a read-only medical summary.
              </p>
            </div>
            <section className="rounded-xl bg-[#f5f8f6] p-3">
              <h3 className="mb-2 flex items-center gap-2 font-semibold">
                <ShieldCheck size={17} />
                Included in this medical summary
              </h3>
              {link.permissions.map((p) => (
                <div key={p} className="flex items-center gap-2 py-0.5">
                  <Check size={15} className="text-emerald-700" />
                  {labels[p]}
                </div>
              ))}
            </section>
            <div className="flex gap-2">
              <input
                ref={field}
                aria-label="Share link"
                readOnly
                value={link.url}
                className="min-w-0 flex-1 rounded-xl border border-gray-200 px-3"
              />
              <button className={subtle} onClick={copy}>
                <Copy size={15} />
                Copy Link
              </button>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <a
                className={primary}
                href={link.url}
                onClick={(e) => {
                  if (Date.now() >= link.end) e.preventDefault();
                }}
                target="_blank"
                rel="noopener noreferrer"
              >
                <ExternalLink size={16} />
                Open Doctor View
              </a>
              <button
                className={danger}
                disabled={busy}
                onClick={() => revoke(link.id)}
              >
                Revoke Link Now
              </button>
            </div>
            <p className="text-xs text-gray-600">
              Closing clears this QR and keeps access active. Save the link now.
              Revoke it later in Family Health Profiles under Manage Shared Access.
            </p>
          </>
        )}
        {notice && (
          <p role="status" className="font-semibold text-emerald-800">
            {notice}
          </p>
        )}
      </div>
    </dialog>
  );
}
