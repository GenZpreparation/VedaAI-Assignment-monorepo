import React from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import UploadPage from "./pages/UploadPage.jsx";
import LoadingPage from "./pages/LoadingPage.jsx";
import MappingScreen from "./pages/MappingScreen.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<UploadPage />} />
      <Route path="/loading" element={<LoadingPage />} />
      <Route path="/mapping" element={<MappingScreen />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
