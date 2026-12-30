import { BrowserRouter, Route, Routes } from "react-router";

import Layout from "./Layout";
import AllocationsPage from "./pages/AllocationsPage";
import AvailabilityPage from "./pages/AvailabilityPage";
import ChangeLogPage from "./pages/ChangeLogPage";
import ChangesPage from "./pages/ChangesPage";
import CoursesPage from "./pages/CoursesPage";
import EventsPage from "./pages/EventsPage";
import GenerationPage from "./pages/GenerationPage";
import GroupsPage from "./pages/GroupsPage";
import HomePage from "./pages/HomePage";
import ProgramsPage from "./pages/ProgramsPage";
import RoomsPage from "./pages/RoomsPage";
import RulesPage from "./pages/RulesPage";
import SchedulePage from "./pages/SchedulePage";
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
          <Route path="grupe" element={<GroupsPage />} />
          <Route path="raspodela" element={<AllocationsPage />} />
          <Route path="dostupnost" element={<AvailabilityPage />} />
          <Route path="pravila" element={<RulesPage />} />
          <Route path="generisanje" element={<GenerationPage />} />
          <Route path="raspored" element={<SchedulePage />} />
          <Route path="otkazani-casovi" element={<ChangesPage />} />
          <Route path="dogadjaji" element={<EventsPage />} />
          <Route path="evidencija" element={<ChangeLogPage />} />
          <Route path="*" element={<HomePage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
