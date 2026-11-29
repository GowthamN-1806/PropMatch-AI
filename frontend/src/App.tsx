import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import { AboutPage } from "./pages/AboutPage";
import { AssistantPage } from "./pages/AssistantPage";
import { ComparePage } from "./pages/ComparePage";
import { DiscoverPage } from "./pages/DiscoverPage";
import { PropertyDetailsPage } from "./pages/PropertyDetailsPage";
import { RecommendationsPage } from "./pages/RecommendationsPage";

export function App() {
  return (
    <BrowserRouter>
      <AppLayout>
        <Routes>
          <Route path="/" element={<DiscoverPage />} />
          <Route path="/properties/:propertyId" element={<PropertyDetailsPage />} />
          <Route path="/recommendations" element={<RecommendationsPage />} />
          <Route path="/compare" element={<ComparePage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppLayout>
    </BrowserRouter>
  );
}

export default App;
