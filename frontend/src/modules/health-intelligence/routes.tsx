import type { RouteObject } from 'react-router-dom';
import { HealthCopilotPage } from './pages/HealthCopilotPage';
import { HealthDashboardPage } from './pages/HealthDashboardPage';
import { HealthTimelinePage } from './pages/HealthTimelinePage';

/**
 * Modular route definitions for Stages 7–8 (Longitudinal Health Memory & Personal Copilot).
 * Mounted under AppLayout in App.tsx so teammate modules can be added independently.
 */
export const healthIntelligenceRoutes: RouteObject[] = [
  {
    path: 'health',
    element: <HealthDashboardPage />,
  },
  {
    path: 'health/timeline',
    element: <HealthTimelinePage />,
  },
  {
    path: 'health/copilot',
    element: <HealthCopilotPage />,
  },
];
