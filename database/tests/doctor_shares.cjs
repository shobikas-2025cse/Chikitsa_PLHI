const { PGlite } = require('@electric-sql/pglite');
const assert = require('node:assert/strict');
const fs = require('node:fs');
async function run() {
  const db = new PGlite();
  await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
 create schema auth; create table auth.users(id uuid primary key);
 create table public.health_profiles(id uuid primary key,user_id uuid,is_archived boolean default false);
 create table public.medical_documents(id uuid primary key,profile_id uuid,storage_path text,extraction_status text);
 grant select on public.medical_documents to service_role;
 grant select,update(is_archived) on public.health_profiles to authenticated;
 insert into auth.users values(gen_random_uuid());
 insert into public.health_profiles(id,user_id) select gen_random_uuid(),id from auth.users;
 grant select on public.health_profiles to service_role;`);
  const migration = fs.readFileSync(
    __dirname + '/../migrations/20261229_doctor_shares.sql',
    'utf8',
  );
  const cron = fs.readFileSync(
    __dirname + '/../setup/doctor_shares_cron.sql',
    'utf8',
  );
  if (process.argv[2]) {
    // Optional original Stage 9 file for an upgrade test in this in-memory database.
    await db.exec(fs.readFileSync(process.argv[2], 'utf8'));
    await db.exec(`insert into public.doctor_share_sessions
      (profile_id,created_by,patient_name,token_hash,permissions,snapshot_data,created_at,expires_at)
      select id,user_id,'Legacy',repeat('f',64),'["basic"]','{"basic":[]}',now(),now()+interval '1 hour'
      from public.health_profiles;
      update public.health_profiles set is_archived=true;`);
  }
  await db.exec(migration);
  await db.exec(cron); // No pg_cron in the disposable database.
  if (process.argv[2]) {
    assert.equal(
      (
        await db.query(
          'select revoked_at is not null and snapshot_data is null as cleared from public.doctor_share_sessions',
        )
      ).rows[0].cleared,
      true,
    );
    await db.exec('update public.health_profiles set is_archived=false');
  }
  const table = 'public.doctor_share_sessions';
  for (const role of ['anon', 'authenticated']) {
    await db.exec('set role ' + role);
    await assert.rejects(
      db.query('select * from ' + table),
      /permission denied/,
    );
    await assert.rejects(
      db.query("select public.read_doctor_share('a','resolve')"),
      /permission denied/,
    );
    await db.exec('reset role');
  }
  await db.exec('set role service_role');
  const insert = `insert into ${table}(profile_id,created_by,patient_name,token_hash,permissions,snapshot_data,file_refs,created_at,expires_at)
 select id,user_id,'Test',repeat('a',64),'["basic"]','{"basic":[]}','{}',now(),now()+interval '2 hours' from public.health_profiles`;
  await assert.rejects(
    db.exec(insert.replace('2 hours', '3 hours')),
    /constraint/,
  );
  await assert.rejects(
    db.exec(insert.replace("id,user_id,'Test'", "id,gen_random_uuid(),'Test'")),
    /Invalid share/,
  );
  await db.exec(insert);
  const row = async (key) =>
    (
      await db.query(
        'select * from public.doctor_share_sessions where token_hash=repeat($1,64)',
        [key],
      )
    ).rows[0];
  const original = await row('a');
  await db.exec('reset role');
  await db.exec(migration);
  await db.exec('set role service_role');
  assert.deepEqual(await row('a'), original);
  for (const invalid of [
    '["basic","unknown"]',
    '["unknown"]',
    '["basic","basic"]',
    '[true]',
  ]) {
    await assert.rejects(
      db.exec(
        insert
          .replace("repeat('a',64)", "repeat('c',64)")
          .replace('["basic"]', invalid),
      ),
      /Invalid share/,
    );
  }
  await assert.rejects(
    db.exec(insert.replace('{"basic":[]}', '{"basic":[],"labs":[]}')),
    /Invalid share/,
  );
  const read = async (purpose) =>
    (
      await db.query(
        "select public.read_doctor_share(repeat('a',64),$1) as data",
        [purpose],
      )
    ).rows[0].data;
  assert.equal(await read('other'), null);
  assert.equal(await read(null), null);
  assert.equal(await read('file'), null);
  assert.ok((await read('resolve')).snapshot);
  assert.equal((await read('status')).snapshot, undefined);
  assert.equal((await row('a')).access_count, 1);
  await db.exec(
    "update public.doctor_share_sessions set revoked_at=now() where token_hash=repeat('a',64)",
  );
  assert.equal(await read('resolve'), null);
  assert.equal((await row('a')).access_count, 1);
  await assert.rejects(
    db.exec('update public.doctor_share_sessions set revoked_at=null'),
    /Invalid share update/,
  );
  await db.exec('select public.cleanup_doctor_shares()');
  assert.equal((await row('a')).snapshot_data, null);
  await db.exec(
    insert
      .replace("repeat('a',64)", "repeat('b',64)")
      .replace('2 hours', '1 millisecond'),
  );
  await new Promise((resolve) => setTimeout(resolve, 20));
  assert.equal(
    (
      await db.query(
        "select public.read_doctor_share(repeat('b',64),'resolve') as data",
      )
    ).rows[0].data,
    null,
  );
  await db.exec('select public.cleanup_doctor_shares()');
  const expired = await row('b');
  assert.equal(expired.snapshot_data, null);
  assert.equal(expired.file_refs, null);
  assert.equal(expired.access_count, 0);
  assert.equal(expired.last_accessed_at, null);
  assert.deepEqual(expired.permissions, ['basic']);

  // Two profiles under the same account, two sessions for the first profile.
  await db.exec('reset role');
  const first = original.profile_id;
  const second = (
    await db.query(
      'insert into public.health_profiles(id,user_id) select gen_random_uuid(),id from auth.users returning id',
    )
  ).rows[0].id;
  const addDocument = async (pid) =>
    (
      await db.query(
        `
    insert into public.medical_documents
    select doc,$1, $2::text || '/' || doc::text || '.pdf','confirmed'
    from (select gen_random_uuid() as doc) d returning id,storage_path`,
        [pid, original.created_by],
      )
    ).rows[0];
  const allowed = await addDocument(first);
  const unlisted = await addDocument(first);
  const foreign = await addDocument(second);
  await db.exec('set role service_role');
  const refs = Object.fromEntries(
    [allowed, unlisted].map((d) => [d.id, { path: d.storage_path }]),
  );
  await db.query(
    `insert into public.doctor_share_sessions
    (profile_id,created_by,patient_name,token_hash,permissions,snapshot_data,file_refs,created_at,expires_at)
    values ($1,$2,'Synthetic',repeat('c',64),'["documents"]',$3,$4,now(),now()+interval '1 hour')`,
    [
      first,
      original.created_by,
      JSON.stringify({ documents: [{ id: allowed.id }] }),
      JSON.stringify(refs),
    ],
  );
  const createBasic = (key, pid) =>
    db.exec(
      insert.replace("repeat('a',64)", "repeat('" + key + "',64)") +
        " where id='" +
        pid +
        "'",
    );
  await createBasic('d', first);
  await createBasic('e', second);
  const access = async (key, purpose, id = null) =>
    (
      await db.query(
        'select public.read_doctor_share(repeat($1,64),$2,$3) as value',
        [key, purpose, id],
      )
    ).rows[0].value;
  assert.deepEqual(await access('c', 'file', allowed.id), refs[allowed.id]);
  assert.equal(await access('c', 'file', unlisted.id), null);
  assert.equal(await access('c', 'file', foreign.id), null);
  assert.equal(await access('d', 'file', allowed.id), null);
  assert.equal(await access('c', 'resolve', allowed.id), null);
  assert.equal((await row('c')).access_count, 0);
  await db.exec('reset role');
  await db.query(
    'update public.medical_documents set profile_id=$1 where id=$2',
    [second, allowed.id],
  );
  await db.exec('set role service_role');
  assert.equal(await access('c', 'file', allowed.id), null);
  await db.exec('reset role');
  await db.query(
    'update public.medical_documents set profile_id=$1 where id=$2',
    [first, allowed.id],
  );
  for (const archived of [true, false]) {
    await db.exec('set role authenticated');
    await db.query(
      'update public.health_profiles set is_archived=$1 where id=$2',
      [archived, first],
    );
    await db.exec('reset role;set role service_role');
    if (archived)
      await assert.rejects(createBasic('9', first), /Invalid share/);
    for (const key of ['c', 'd']) {
      assert.equal(await access(key, 'resolve'), null);
      assert.equal(await access(key, 'status'), null);
      assert.equal(await access(key, 'file', allowed.id), null);
      const session = await row(key);
      assert.ok(session.revoked_at);
      assert.equal(session.snapshot_data, null);
      assert.equal(session.file_refs, null);
      assert.equal(session.access_count, 0);
    }
    assert.ok(await access('e', 'status'));
  }
  await createBasic('9', first);
  assert.ok(await access('9', 'resolve'));
  await db.exec('reset role');
  await db.exec(migration);
  assert.equal(await access('c', 'resolve'), null);
  assert.ok(await access('9', 'status'));
  await db.close();
  console.log('PostgreSQL sharing checks passed');
}
run().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
