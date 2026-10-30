import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "sonner";
import Admin from "@/pages/Admin";
import Player from "@/pages/Player";

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <Routes>
          <Route path="/player" element={<Player />} />
          <Route path="/admin/*" element={<Admin />} />
          <Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster theme="dark" position="top-center" richColors />
    </div>
  );
}

export default App;
