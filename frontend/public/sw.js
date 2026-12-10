/* Chikitsa Web Push Service Worker */

self.addEventListener('push', (event) => {
  let data = {
    title: 'Chikitsa Hospital Reminder',
    body: 'You are near a registered hospital. Open Chikitsa to view your checklist.',
    url: '/',
  };
  if (event.data) {
    try {
      const parsed = event.data.json();
      if (parsed && typeof parsed.title === 'string') data.title = parsed.title;
      if (parsed && typeof parsed.body === 'string') data.body = parsed.body;
      if (parsed && typeof parsed.url === 'string') data.url = parsed.url;
    } catch {
      // Fall back to neutral lock-screen-safe text
    }
  }

  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      tag: 'chikitsa-hospital-reminder',
      renotify: false,
      data: { url: data.url },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ('focus' in client) return client.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow(targetUrl);
      return undefined;
    }),
  );
});
