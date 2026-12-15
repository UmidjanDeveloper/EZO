// Distances in office-rig scene units. Solve each hip and knee for a stationary
// supporting foot. The other foot follows an arc during its half of the stride.
const clamp = (n: number) => Math.min(1, Math.max(0, n));
export function stepPose(progress: number, side: number, yaw: number, bodyY: number, forward = 0) {
  const t = clamp(2 * progress - (side > 0 ? 1 : 0));
  const advance = t * t * (3 - 2 * t);
  const lift = 54 * Math.sin(Math.PI * t) ** 2;
  const hipOffset = side * 105;
  const x = hipOffset + 112 * (progress - advance);
  const z = 225 * (advance - progress) + forward;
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

function ease(value: number, start: number, end: number) {
  const t = clamp((value - start) / (end - start));
  return t * t * (3 - 2 * t);
}

// The chair frame hands over to world coordinates as the desk leaves view.
// Bring the centre of mass over both feet before stepping. Play backwards to sit.
export function transitionPose(progress: number) {
  const release = ease(progress, .06, .24);
  const seated = 1 - ease(progress, .24, .54);
  const walk = ease(progress, .54, 1);
  const swing = Math.sin(2 * Math.PI * walk);
  const bodyY = -625 - 360 * seated - 14 * swing ** 2;
  const forward = 365 * seated;
  return {
    walk, swing, forward, bodyY,
    x: 112 * (1 - walk) * release,
    y: -600 + (bodyY + 600) * release,
    z: (-225 * (1 - walk) - forward) * release,
    lean: .24 * ease(progress, .05, .26) * (1 - ease(progress, .26, .52)),
    reach: ease(progress, .14, .55),
    yaw: -.21 * Math.sin(Math.PI * walk),
  };
}

// Article references use the index finger. Summaries use an open palm.
export function handCurl(kind: string, digit: number, joint: number) {
  if (digit === 0) return 0;
  return kind === "explain" ? .1 + digit * .035 : .59 + joint * .29 + digit * .06;
}
