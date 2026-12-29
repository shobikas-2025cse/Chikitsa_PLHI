import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';

const root = createRoot(document.getElementById('root')!);
if (/^\/doctor-share\/?$/.test(location.pathname)) {
  // Consume the fragment before importing any patient auth or router modules.
  let token = location.hash.slice(1);
  history.replaceState(null, '', '/doctor-share');
  const takeToken = () => {
    const value = token;
    token = '';
    return value;
  };
  void import('./sharing/DoctorView').then(({ DoctorView }) => {
    root.render(<DoctorView takeToken={takeToken} />);
  });
} else {
  void import('./App').then(({ App }) => root.render(<StrictMode><App /></StrictMode>));
}
