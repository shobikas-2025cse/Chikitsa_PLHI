import { useEffect, useRef, useState } from 'react';
import { Clock3, ShieldCheck, FileText } from 'lucide-react';
import {
  labels,
  remaining,
  deadline,
  localTime,
  subtle,
  type Original,
  type Category,
  type Timing,
} from './shared';

type Row = Record<string, string | number | null>;
type Summary = Timing & {
  created_at: string;
  snapshot: Partial<Record<Exclude<Category, 'documents'>, Row[]>> & {
    documents?: Original[];
  };
};
const denied =
  'This medical sharing link has expired or been revoked. Please request a new link from the patient.';

class AccessDenied extends Error {}

async function request(
  path: string,
  token: string,
  signal: AbortSignal,
  document_id?: string,
) {
  const api = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/$/, '');
  if (
    !api ||
    (import.meta.env.PROD &&
      (!api.startsWith('https://') || location.protocol !== 'https:'))
  )
    throw Error();
  const response = await fetch(api + '/doctor-shares/' + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, document_id }),
    signal: AbortSignal.any([
      signal,
      AbortSignal.timeout(path === 'preview' ? 60000 : 30000),
    ]),
    credentials: 'omit',
    cache: 'no-store',
    referrerPolicy: 'no-referrer',
    redirect: 'error',
  });
  if (response.status === 403) throw new AccessDenied();
  if (!response.ok) throw Error();
  return response;
}

export function DoctorView({ takeToken }: { takeToken: () => string }) {
  const [data, setData] = useState<Summary>();
  const [blocked, block] = useState(false);
  const [failure, setFailure] = useState('');
  const [clock, setClock] = useState('');
  const [preview, setPreview] = useState<{ url: string; pdf: boolean }>();
  const [loading, setLoading] = useState(false);
  const show = useRef<(id: string) => void>(() => {});
  const hide = useRef(() => {});
  useEffect(() => {
    document.title = 'Chikitsa AI | Read-Only Medical Summary';
    let token = takeToken();
    const controller = new AbortController();
    const { signal } = controller;
    let end = 0,
      checking = false,
      file = '',
      poll = 0,
      timer = 0;
    hide.current = () => {
      if (file) URL.revokeObjectURL(file);
      file = '';
      setPreview(undefined);
    };
    function clear() {
      controller.abort();
      token = '';
      hide.current();
      setData(undefined);
      block(true);
      clearInterval(poll);
      clearInterval(timer);
    }
    function update() {
      if (Date.now() >= end) clear();
      else setClock(remaining(end));
    }
    async function validate(initial = false) {
      if (checking || signal.aborted) return;
      checking = true;
      try {
        const sent = Date.now();
        const response = await request(
          initial ? 'resolve' : 'status',
          token,
          signal,
        );
        const result = await response.json();
        if (signal.aborted) return;
        end = deadline(result, sent);
        update();
        if (initial && !signal.aborted) {
          setData(result);
          poll = window.setInterval(() => validate(), 15000);
          timer = window.setInterval(update, 1000);
        }
      } catch (error) {
        if (!signal.aborted && !(error instanceof AccessDenied)) {
          setFailure(
            'Access could not be verified. Reopen the original link to try again.',
          );
        }
        clear();
      } finally {
        checking = false;
      }
    }
    show.current = async (id) => {
      hide.current();
      setLoading(true);
      try {
        const response = await request('preview', token, signal, id);
        const blob = await response.blob();
        if (signal.aborted || Date.now() >= end) return;
        file = URL.createObjectURL(blob);
        setPreview({ url: file, pdf: blob.type === 'application/pdf' });
      } catch (error) {
        if (!signal.aborted && !(error instanceof AccessDenied))
          setFailure(
            'Document access is unavailable. Reopen the original link to check access.',
          );
        clear();
      } finally {
        setLoading(false);
      }
    };
    function visible() {
      if (!document.hidden && end) {
        update();
        void validate();
      }
    }
    window.addEventListener('pagehide', clear);
    document.addEventListener('visibilitychange', visible);
    window.addEventListener('focus', visible);
    if (token) void validate(true);
    else clear();
    return () => {
      clear();
      window.removeEventListener('pagehide', clear);
      document.removeEventListener('visibilitychange', visible);
      window.removeEventListener('focus', visible);
    };
  }, [takeToken]);
  return (
    <main className="mx-auto max-w-5xl space-y-5 px-3 py-6 sm:px-6">
      <header className="rounded-2xl bg-[#20574d] p-5 text-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <strong className="text-xl tracking-tight">Chikitsa AI</strong>
          {data && (
            <span className="flex items-center gap-2 font-semibold tabular-nums">
              <Clock3 size={17} />
              {clock} remaining
            </span>
          )}
        </div>
        <h1 className="mt-5 inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-sm font-medium">
          <ShieldCheck size={16} />
          Read-Only Medical Summary
        </h1>
        {data && (
          <p className="mt-2 text-sm text-emerald-50">
            Snapshot generated {localTime(data.created_at)}
          </p>
        )}
      </header>
      {!data ? (
        <p role="status" className="rounded-2xl bg-white p-6">
          {blocked ? failure || denied : 'Checking access…'}
        </p>
      ) : (
        (Object.keys(labels) as Category[]).map((key) => {
          const rows = data.snapshot[key];
          if (!rows?.length) return null;
          return (
            <section
              key={key}
              className="overflow-hidden rounded-2xl border border-[#dce6df] bg-white shadow-sm"
            >
              <h2 className="px-4 pt-4 text-lg font-bold text-[#265f51]">
                {labels[key]}
              </h2>
              {key === 'prescriptions' && (
                <p className="px-4 text-sm">
                  Historical prescriptions only. Current use is unconfirmed.
                </p>
              )}
              {key === 'comparison' && (
                <p className="px-4 text-sm">
                  Change uses the comparison unit. Missing or incompatible
                  measurements may have no change value.
                </p>
              )}
              {key === 'documents' ? (
                <div className="divide-y divide-gray-100 px-4">
                  {data.snapshot.documents?.map((d) => (
                    <div
                      key={d.id}
                      className="flex flex-wrap items-center justify-between gap-3 py-4"
                    >
                      <div className="break-all">
                        <strong>{d.name}</strong>
                        <p>
                          {d.type} · {d.date || 'Undated'}
                        </p>
                      </div>
                      <button
                        className={subtle}
                        disabled={loading}
                        onClick={() => show.current(d.id)}
                      >
                        <FileText size={16} />
                        View document
                      </button>
                    </div>
                  ))}
                  {preview && (
                    <div className="pb-4">
                      <button className={subtle} onClick={() => hide.current()}>
                        Close preview
                      </button>
                      {preview.pdf ? (
                        <iframe
                          title="Original document"
                          src={preview.url}
                          className="mt-2 h-[70vh] w-full"
                        />
                      ) : (
                        <img
                          src={preview.url}
                          alt="Original document"
                          className="mt-2 max-w-full"
                        />
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <Table rows={rows as Row[]} />
              )}
            </section>
          );
        })
      )}
    </main>
  );
}

function Table({ rows }: { rows: Row[] }) {
  const keys = Object.keys(rows[0]).filter(
    (k) =>
      rows.some((r) => r[k] != null) ||
      ['Reference', 'Range status', 'Report date'].includes(k),
  );
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="bg-[#edf5f1]">
          <tr>
            {keys.map((k) => (
              <th scope="col" className="whitespace-nowrap px-4 py-3" key={k}>
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-t border-[#edf1ee]">
              {keys.map((k) => (
                <td
                  className="max-w-md whitespace-pre-wrap break-words px-4 py-3 align-top"
                  key={k}
                >
                  {row[k] ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
