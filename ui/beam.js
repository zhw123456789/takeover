// core.vehicle.beam_matrix transforms a unit cone with its tip at +Y.
// A beam is light in the air and must never write depth over the subject.
import * as THREE from "three";

export function beamMesh({glow}) {
  const material = new THREE.MeshBasicMaterial({
    color: glow.color,
    transparent: true,
    opacity: Math.min(0.12, glow.strength),
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  return new THREE.Mesh(new THREE.ConeGeometry(0.5, 1, 24, 1, true), material);
}
