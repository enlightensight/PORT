import mapboxgl from "mapbox-gl";
import { useEffect, useRef } from "react";

mapboxgl.accessToken = "YOUR_MAPBOX_TOKEN";

export default function MapView({ onBlockClick }) {
  const mapContainer = useRef(null);

  useEffect(() => {
    const map = new mapboxgl.Map({
      container: mapContainer.current,
      style: "mapbox://styles/mapbox/satellite-v9",
      center: [72.95, 18.95],
      zoom: 16
    });

    map.on("load", () => {
      map.addSource("blocks", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: [
            {
              type: "Feature",
              properties: { name: "A1" },
              geometry: {
                type: "Polygon",
                coordinates: [[
                  [72.9501, 18.9501],
                  [72.9510, 18.9501],
                  [72.9510, 18.9510],
                  [72.9501, 18.9510],
                  [72.9501, 18.9501]
                ]]
              }
            }
          ]
        }
      });

      map.addLayer({
        id: "blocks-layer",
        type: "fill",
        source: "blocks",
        paint: {
          "fill-color": "#00ff88",
          "fill-opacity": 0.4
        }
      });

      map.on("click", "blocks-layer", (e) => {
        const block = e.features[0].properties.name;
        onBlockClick(block);
      });
    });

    return () => map.remove();
  }, []);

  return <div ref={mapContainer} style={{ height: "100vh" }} />;
}
