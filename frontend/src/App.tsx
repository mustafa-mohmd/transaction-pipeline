import { useState } from "react";

import { JobStatusPage } from "./pages/JobStatusPage";
import { UploadPage } from "./pages/UploadPage";

type View =
  | { name: "upload" }
  | { name: "status"; jobId: string };

export default function App() {
  const [view, setView] = useState<View>({ name: "upload" });

  if (view.name === "status") {
    return (
      <JobStatusPage
        jobId={view.jobId}
        onUploadAnother={() => setView({ name: "upload" })}
      />
    );
  }

  return (
    <UploadPage
      onUploadSuccess={(jobId) => setView({ name: "status", jobId })}
    />
  );
}
