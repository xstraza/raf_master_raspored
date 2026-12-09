import { BrowserRouter, Route, Routes } from "react-router";

import Layout from "./Layout";
import AllocationsPage from "./pages/AllocationsPage";
import CoursesPage from "./pages/CoursesPage";
import HomePage from "./pages/HomePage";
import ProgramsPage from "./pages/ProgramsPage";
import RoomsPage from "./pages/RoomsPage";
import TeachersPage from "./pages/TeachersPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route path="nastavnici" element={<TeachersPage />} />
          <Route path="predmeti" element={<CoursesPage />} />
          <Route path="programi" element={<ProgramsPage />} />
          <Route path="ucionice" element={<RoomsPage />} />
          <Route path="raspodela" element={<AllocationsPage />} />
          <Route path="*" element={<HomePage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
