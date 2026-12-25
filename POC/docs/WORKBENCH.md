# Vision Workbench 0.3.0

Open Vision Workbench from the capture screen. A desktop snapshot is frozen when entering; no continuous analysis or input automation is performed. The default source is the original goblin fixture. Import PNG, JPEG or WebP from disk. Images are decoded locally and normalized to PNG for analysis; maximum four megapixels and 12 MB encoded input.

Adjust HSV bounds (OpenCV H 0–179, S/V 0–255), minimum contour area, click a source pixel for RGB/HSV, or select Drag ROI and drag across the source. Clear ROI restores full-image analysis. Source, mask and contour overlay share the same image coordinates. Regions are color-connected components, not semantic detections. At most 200 contours are drawn. No persistent upload storage is used.

## Acceptance
- Run setup.ps1; expect ten tests and a successful TypeScript/Vite build.
- Start the app; verify original capture workflow still works.
- Open Vision Workbench; default full-range mask is white (4620 pixels).
- Click a pixel, verify RGB and HSV; drag ROI and verify matched count changes.
- Import an image and test thresholding. Return to capture and verify preview resumes only when explicitly started.

Backend tests were run against the available local Python/OpenCV environment, not the exact pinned Windows environment. The original MSS test requires MSS, unavailable in this build environment. Frontend compilation and browser interaction must be verified on the target machine. No dependency changes are required.
