import { useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import {
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  RotateCw,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { documentUrl } from "../api";

import "react-pdf/dist/Page/AnnotationLayer.css";
import "react-pdf/dist/Page/TextLayer.css";

pdfjs.GlobalWorkerOptions.workerSrc = new URL(
  "pdfjs-dist/build/pdf.worker.min.mjs",
  import.meta.url,
).toString();

function fitRectangle(viewport, bbox) {
  const [firstX, firstY] = viewport.convertToViewportPoint(bbox[0], bbox[1]);
  const [secondX, secondY] = viewport.convertToViewportPoint(bbox[2], bbox[3]);
  const left = Math.min(firstX, secondX);
  const top = Math.min(firstY, secondY);
  return {
    left,
    top,
    width: Math.abs(secondX - firstX),
    height: Math.abs(secondY - firstY),
  };
}

function PdfViewer({
  pageNumber,
  onPageChange,
  bbox,
  isLoadingSource,
  onLoadError,
}) {
  const containerRef = useRef(null);
  const [containerWidth, setContainerWidth] = useState(0);
  const [pdfDocument, setPdfDocument] = useState(null);
  const [pdfPage, setPdfPage] = useState(null);
  const [pageCount, setPageCount] = useState(0);
  const [rotation, setRotation] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [loadError, setLoadError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [pageInput, setPageInput] = useState(String(pageNumber));

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const observer = new ResizeObserver((entries) => {
      setContainerWidth(entries[0]?.contentRect.width ?? 0);
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setPageInput(String(pageNumber));
  }, [pageNumber]);

  useEffect(() => {
    let active = true;
    setPdfPage(null);
    if (!pdfDocument || pageNumber < 1 || pageNumber > pdfDocument.numPages) {
      return () => {
        active = false;
      };
    }
    pdfDocument
      .getPage(pageNumber)
      .then((page) => {
        if (active) setPdfPage(page);
      })
      .catch(() => {
        if (active) {
          const message = "This PDF page could not be loaded. Try another page.";
          setLoadError(message);
          onLoadError(message);
        }
      });
    return () => {
      active = false;
    };
  }, [pdfDocument, pageNumber, onLoadError]);

  const availableWidth = Math.max(220, Math.min(containerWidth - 36, 720));
  const viewportScale = useMemo(() => {
    if (!pdfPage) return 1;
    const rotatedUnitViewport = pdfPage.getViewport({ scale: 1, rotation });
    return (availableWidth / rotatedUnitViewport.width) * zoom;
  }, [availableWidth, pdfPage, rotation, zoom]);
  const viewport = useMemo(
    () => pdfPage?.getViewport({ scale: viewportScale, rotation }) ?? null,
    [pdfPage, rotation, viewportScale],
  );
  const highlight = useMemo(
    () => (viewport && bbox ? fitRectangle(viewport, bbox) : null),
    [bbox, viewport],
  );

  function handleDocumentLoaded(document) {
    setPdfDocument(document);
    setPageCount(document.numPages);
    setLoadError(null);
  }

  function handleDocumentError() {
    const message = "The original book could not be opened. Check the API and PDF path.";
    setLoadError(message);
    onLoadError(message);
  }

  function changePage(nextPage) {
    if (nextPage < 1 || (pageCount > 0 && nextPage > pageCount)) return;
    onPageChange(nextPage);
  }

  function commitPageInput() {
    const nextPage = Number(pageInput);
    if (Number.isInteger(nextPage) && nextPage >= 1 && nextPage <= pageCount) {
      changePage(nextPage);
    } else {
      setPageInput(String(pageNumber));
    }
  }

  return (
    <section className="pdf-viewer" aria-label="PDF page viewer">
      <div className="pdf-toolbar">
        <div className="page-controls">
          <button
            aria-label="Previous PDF page"
            className="toolbar-button"
            disabled={pageNumber <= 1}
            onClick={() => changePage(pageNumber - 1)}
          >
            <ChevronLeft size={17} />
          </button>
          <label className="page-indicator">
            <span className="sr-only">PDF page</span>
            <input
              aria-label="PDF page number"
              inputMode="numeric"
              max={pageCount || undefined}
              min={1}
              type="number"
              value={pageInput}
              onChange={(event) => setPageInput(event.target.value)}
              onBlur={commitPageInput}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  commitPageInput();
                }
              }}
            />
            <span>/ {pageCount || "--"}</span>
          </label>
          <button
            aria-label="Next PDF page"
            className="toolbar-button"
            disabled={pageCount > 0 && pageNumber >= pageCount}
            onClick={() => changePage(pageNumber + 1)}
          >
            <ChevronRight size={17} />
          </button>
        </div>
        <div className="zoom-controls">
          <button
            aria-label="Zoom out"
            className="toolbar-button"
            disabled={zoom <= 0.75}
            onClick={() => setZoom((value) => Math.max(0.75, value - 0.15))}
          >
            <ZoomOut size={16} />
          </button>
          <span>{Math.round(zoom * 100)}%</span>
          <button
            aria-label="Zoom in"
            className="toolbar-button"
            disabled={zoom >= 1.8}
            onClick={() => setZoom((value) => Math.min(1.8, value + 0.15))}
          >
            <ZoomIn size={16} />
          </button>
          <span className="toolbar-divider" />
          <button
            aria-label="Rotate PDF page"
            className="toolbar-button"
            onClick={() => setRotation((value) => (value + 90) % 360)}
          >
            <RotateCw size={16} />
          </button>
        </div>
      </div>

      <div className="pdf-scroll-area" ref={containerRef}>
        {loadError ? (
          <div className="pdf-error" role="alert">
            <div className="pdf-error-icon"><RotateCw size={19} /></div>
            <strong>We couldn&apos;t open the book.</strong>
            <span>{loadError}</span>
            <button className="text-button" onClick={() => {
              setLoadError(null);
              setPdfDocument(null);
              setReloadKey((value) => value + 1);
            }}>
              Try again
            </button>
          </div>
        ) : (
          <Document
            key={reloadKey}
            file={documentUrl()}
            onLoadSuccess={handleDocumentLoaded}
            onLoadError={handleDocumentError}
            loading={
              <div className="pdf-loading">
                <LoaderCircle className="spin" size={22} />
                <span>Opening your book...</span>
              </div>
            }
            error={
              <div className="pdf-loading" role="status">
                <span>Preparing the recovery option...</span>
              </div>
            }
            suspense={false}
            className="pdf-document"
          >
            {viewport ? (
              <div
                className="pdf-page-frame"
                style={{ width: viewport.width, height: viewport.height }}
              >
                <Page
                  pageNumber={pageNumber}
                  scale={viewportScale}
                  rotate={rotation}
                  loading={
                    <div className="pdf-loading">
                      <LoaderCircle className="spin" size={22} />
                      <span>Rendering page {pageNumber}...</span>
                    </div>
                  }
                  renderTextLayer
                  renderAnnotationLayer
                  error={
                    <div className="pdf-loading" role="status">
                      <span>This page could not be rendered.</span>
                    </div>
                  }
                  suspense={false}
                  onLoadError={handleDocumentError}
                />
                {highlight && (
                  <div
                    aria-label="Highlighted source location"
                    className={`pdf-highlight ${isLoadingSource ? "is-loading" : ""}`}
                    style={highlight}
                  />
                )}
              </div>
            ) : (
              <div className="pdf-loading">
                <LoaderCircle className="spin" size={22} />
                <span>
                  {pdfDocument ? "Preparing page..." : "Opening your book..."}
                </span>
              </div>
            )}
          </Document>
        )}
      </div>
    </section>
  );
}

export default PdfViewer;
