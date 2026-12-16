import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LoadingSpinner } from "./components/UiStates";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { DatasetProvider } from "./context/DatasetContext";
import { AnomalyDetectionPage } from "./pages/AnomalyDetectionPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DataCleaningPage } from "./pages/DataCleaningPage";
import { DataProfilingPage } from "./pages/DataProfilingPage";
import { DataQualityPage } from "./pages/DataQualityPage";
import { DatasetManagementPage } from "./pages/DatasetManagementPage";
import { DatasetPreviewPage } from "./pages/DatasetPreviewPage";
import { DatasetUploadPage } from "./pages/DatasetUploadPage";
import { DriftMonitoringPage } from "./pages/DriftMonitoringPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UserProfilePage } from "./pages/UserProfilePage";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingSpinner label="Verifying session..." />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function PublicOnlyRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <DatasetProvider>
        <BrowserRouter>
          <Routes>
            <Route
              path="/login"
              element={
                <PublicOnlyRoute>
                  <LoginPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/register"
              element={
                <PublicOnlyRoute>
                  <RegisterPage />
                </PublicOnlyRoute>
              }
            />

            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="upload" element={<DatasetUploadPage />} />
              <Route path="datasets" element={<DatasetManagementPage />} />
              <Route path="preview" element={<DatasetPreviewPage />} />
              <Route path="profiling" element={<DataProfilingPage />} />
              <Route path="quality" element={<DataQualityPage />} />
              <Route path="anomalies" element={<AnomalyDetectionPage />} />
              <Route path="cleaning" element={<DataCleaningPage />} />
              <Route path="drift" element={<DriftMonitoringPage />} />
              <Route path="reports" element={<ReportsPage />} />
              <Route path="profile" element={<UserProfilePage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </DatasetProvider>
    </AuthProvider>
  );
}
