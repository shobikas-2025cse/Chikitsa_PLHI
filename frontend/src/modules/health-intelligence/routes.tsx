import type { RouteObject } from 'react-router-dom';
import { HealthComparisonPage } from './pages/HealthComparisonPage';
import { HealthCopilotPage } from './pages/HealthCopilotPage';
import { HealthDashboardPage } from './pages/HealthDashboardPage';
import { HealthTimelinePage } from './pages/HealthTimelinePage';
import { HealthTrendsPage } from './pages/HealthTrendsPage';
import { DocumentIntakePage } from './pages/DocumentIntakePage';
import { DocumentLibraryPage } from './pages/DocumentLibraryPage';
import { FamilyProfilesPage } from './pages/FamilyProfilesPage';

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
    path: 'health/documents',
    element: <DocumentLibraryPage />,
  },
  {
    path: 'health/documents/new',
    element: <DocumentIntakePage />,
  },
  {
    path: 'health/timeline',
    element: <HealthTimelinePage />,
  },
  {
    path: 'health/comparison',
    element: <HealthComparisonPage />,
  },
  {
    path: 'health/trends',
    element: <HealthTrendsPage />,
  },
  {
    path: 'health/copilot',
    element: <HealthCopilotPage />,
  },
  {
    path: 'health/profiles',
    element: <FamilyProfilesPage />,
  },
];
