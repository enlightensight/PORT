import { useState } from "react";
import MapView from "./MapView";
import GridView from "./GridView";

export default function App() {
  const [block, setBlock] = useState(null);

  return (
    <div style={{ display: "flex" }}>
      <div style={{ width: "70%" }}>
        <MapView onBlockClick={setBlock} />
      </div>
      <div style={{ width: "30%", padding: "10px" }}>
        {block && <GridView block={block} />}
      </div>
    </div>
  );
}
