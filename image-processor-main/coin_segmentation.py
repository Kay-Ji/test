"""Detect circular rims under uneven lighting and separate adjacent disks."""
import cv2
import numpy as np


def coin_markers(gray):
    # Keep the Hough accumulator bounded on large uploads.
    scale = min(1.0, 1100 / max(gray.shape))
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    smooth = cv2.GaussianBlur(small, (5, 5), 1.4)
    contrast = cv2.createCLAHE(2, (8, 8)).apply(smooth)
    foreground = np.zeros_like(gray)
    cores = np.zeros_like(gray)
    if min(small.shape) < 12:
        return foreground, cores, []
    circles = cv2.HoughCircles(
        contrast, cv2.HOUGH_GRADIENT_ALT, 1.25, 10, param1=150, param2=0.65,
        minRadius=5, maxRadius=max(6, min(small.shape) // 3),
    )
    if circles is not None and len(circles[0]) >= 5:
        radii = circles[0, :, 2]
        typical = np.median(radii)
        if np.median(np.abs(radii - typical)) < typical * 0.2:
            # Similar denominations: suppress texture and arcs spanning several coins.
            refined = cv2.HoughCircles(
                contrast, cv2.HOUGH_GRADIENT, 1, typical * 1.5,
                param1=85, param2=25, minRadius=max(4, int(0.65 * typical)),
                maxRadius=int(1.45 * typical),
            )
            if refined is not None:
                # Retain smaller rims from the unrestricted pass outside refined disks.
                extra = [c for c in circles[0] if c[2] < 0.65 * typical and
                         all(np.hypot(c[0]-u, c[1]-v) > r for u, v, r in refined[0])]
                circles = np.array([[*refined[0], *extra]])
    accepted = []
    for x, y, radius in ([] if circles is None else circles[0] / scale):
        # Multiple concentric rims on the same coin yield the same center.
        if any(np.hypot(x-u, y-v) < 0.75 * min(radius, r) for u, v, r in accepted):
            continue
        accepted.append((x, y, radius))
        center = (round(float(x)), round(float(y)))
        cv2.circle(foreground, center, round(float(radius)), 255, -1)
        cv2.circle(cores, center, max(1, round(float(radius) * 0.45)), 255, -1)
    return foreground, cores, accepted


def split_touching(binary, cores):
    cores = cv2.bitwise_and(cores, binary)
    _, markers = cv2.connectedComponents(cores)
    # Pad so objects touching the image edge also have an exterior boundary.
    padded = cv2.copyMakeBorder(binary, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
    markers = np.pad(markers, 1)
    markers[padded == 0] = markers.max() + 1
    cv2.watershed(cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR), markers)
    separated = binary.copy()
    boundaries = (markers[1:-1, 1:-1] <= 0).astype(np.uint8)
    separated[cv2.dilate(boundaries, np.ones((3, 3), np.uint8)) > 0] = 0
    return separated, cores
