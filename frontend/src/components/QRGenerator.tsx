import { useState, useEffect, useCallback } from "react";
import { Download, QrCode, X, Printer } from "lucide-react";

interface QRGeneratorProps {
  tableName: string;
  siteUrl?: string;
  onClose: () => void;
}

/**
 * A table's QR code, made on the server: the address carries the table's secret key,
 * so it can't be built here. Printing many codes is done in the manager app.
 */
export function QRGenerator({ tableName, onClose }: QRGeneratorProps) {
  const [svg, setSvg] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const q = encodeURIComponent(JSON.stringify([tableName]));
    fetch(`/api/method/servepos.api.admin.table_qr?tables=${q}`, { credentials: "include" })
      .then((r) => r.json())
      .then((d) => {
        const row = d?.message?.[0];
        if (!row) throw new Error("No QR code");
        setSvg(row.svg);
        setUrl(row.url);
      })
      .catch(() => setError("Could not make the QR code. Open the manager app: Floor > QR codes."));
  }, [tableName]);

  const handleDownload = useCallback(() => {
    if (!svg) return;
    const a = document.createElement("a");
    a.href = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    a.download = `QR ${tableName}.svg`;
    a.click();
  }, [svg, tableName]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={onClose}>
      <div className="w-[320px] rounded-xl bg-white p-6 text-center shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-lg font-semibold text-gray-900">
            <QrCode className="h-5 w-5" /> {tableName}
          </h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600"><X className="h-5 w-5" /></button>
        </div>
        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : (
          <div className="mx-auto h-[200px] w-[200px] [&_svg]:h-full [&_svg]:w-full" dangerouslySetInnerHTML={{ __html: svg }} />
        )}
        <p className="mt-3 break-all text-xs text-gray-500">{url}</p>
        <button
          onClick={handleDownload}
          disabled={!svg}
          className="mt-4 inline-flex items-center gap-2 rounded-lg bg-gray-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          <Download className="h-4 w-4" /> Download
        </button>
      </div>
    </div>
  );
}

export function BulkQRGenerator({
  onClose,
}: {
  tables: { name: string; table_name: string; room?: string }[];
  siteUrl?: string;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={onClose}>
      <div className="w-[360px] rounded-xl bg-white p-6 text-center shadow-xl" onClick={(e) => e.stopPropagation()}>
        <Printer className="mx-auto mb-3 h-8 w-8 text-gray-700" />
        <p className="text-sm text-gray-700">Table QR codes are printed from the manager app, with each table's secret key.</p>
        <div className="mt-4 flex justify-center gap-2">
          <button onClick={onClose} className="rounded-lg border px-4 py-2 text-sm">Close</button>
          <a href="/manage/floor/qr" target="_blank" rel="noreferrer" className="rounded-lg bg-gray-900 px-4 py-2 text-sm font-medium text-white">
            Open QR codes
          </a>
        </div>
      </div>
    </div>
  );
}
