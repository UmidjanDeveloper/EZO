// Distances in office-rig scene units. Solve each hip and knee for a stationary
// supporting foot. The other foot follows an arc during its half of the stride.
const clamp = (n: number) => Math.min(1, Math.max(0, n));
export function stepPose(progress: number, side: number, yaw: number, bodyY: number) {
  const t = clamp(2 * progress - (side > 0 ? 1 : 0));
  const advance = t * t * (3 - 2 * t);
  const lift = 54 * Math.sin(Math.PI * t) ** 2;
  const hipOffset = side * 105;
  const x = hipOffset + 112 * (progress - advance);
  const z = 225 * (advance - progress);
  const dx = x * Math.cos(yaw) - z * Math.sin(yaw) - hipOffset;
  const dz = z * Math.cos(yaw) + x * Math.sin(yaw);
  const drop = bodyY - 331 + 1719 - lift;
  const vertical = Math.hypot(dx, drop);
  const distance = Math.min(774, Math.hypot(vertical, dz));
  const thigh = 385,
    shin = 389;
  const acos = (cos: number) => Math.acos(Math.max(-1, Math.min(1, cos)));
  const knee = acos((distance ** 2 - thigh ** 2 - shin ** 2) / (2 * thigh * shin));
  const hip = -Math.atan2(dz, vertical) - acos((distance ** 2 + thigh ** 2 - shin ** 2) / (2 * thigh * distance));
  return { hip, knee, roll: Math.atan2(dx, drop), lift };
}

// The desk supports both wrists. Only walking and a deliberate presentation
// change the arm pose. Speech amplitude is intentionally not an input.
export function armPose(side: number, reach: number, swing: number) {
  return {
    pitch: reach * (0.29 + 0.24 * swing * side),
    shoulder: -0.22 * reach * side,
    elbow: 1.56 * reach * side,
    wrist: -0.12 * reach,
  };
}
