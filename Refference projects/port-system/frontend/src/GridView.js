import { useEffect, useState } from "react";

export default function GridView({ block }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    fetch(`http://localhost:8000/block/${block}`)
      .then(res => res.json())
      .then(setData);
  }, [block]);

  if (!data) return <div>Loading...</div>;

  const cells = [];

  for (let r = 1; r <= data.rows; r++) {
    for (let b = 1; b <= data.bays; b++) {
      const slot = data.slots.find(s => s.row === r && s.bay === b);

      cells.push(
        <div
          key={`${r}-${b}`}
          className={`cell ${slot?.occupied ? "red" : "green"}`}
        />
      );
    }
  }

  return <div className="grid">{cells}</div>;
}
