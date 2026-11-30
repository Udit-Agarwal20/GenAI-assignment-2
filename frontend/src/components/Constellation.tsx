import { Canvas, useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { BufferGeometry, Float32BufferAttribute, Group, Vector3 } from 'three'

function Sculpture() {
  const group = useRef<Group>(null)
  const {points, lines, inner} = useMemo(() => {
    const count = 112
    const points = Array.from({length: count}, (_, i) => {
      const y = 1 - 2 * (i + .5) / count
      const radius = Math.sqrt(1 - y * y)
      const angle = i * 2.39996323
      const shape = 1.64 * (1 + .07 * Math.sin(i * 1.7))
      return new Vector3(Math.cos(angle) * radius * shape, y * shape, Math.sin(angle) * radius * shape)
    })
    const positions: number[] = []
    for (let a = 0; a < count; a++) for (let b = a + 1; b < count; b++) {
      if (points[a].distanceTo(points[b]) < .65) positions.push(...points[a].toArray(), ...points[b].toArray())
    }
    const lines = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(positions, 3))
    const inner = points.filter((_, i) => i % 6 === 0).map((p, i) => p.clone().multiplyScalar(.25 + .65 * Math.sin(i * 1.28) ** 2))
    return {points, lines, inner}
  }, [])
  useFrame(({pointer, clock}, d) => {
    if (!group.current) return
    group.current.rotation.y += d * .13
    group.current.rotation.x += (pointer.y * .28 - group.current.rotation.x) * d * 2
    group.current.rotation.z = -.2 + Math.sin(clock.elapsedTime * .38) * .08 + pointer.x * .13
  })
  return <group ref={group} rotation={[.3,.3,-.2]}>
    <lineSegments geometry={lines}><lineBasicMaterial color="#9ec7a0" transparent opacity={.28} /></lineSegments>
    {points.map((p, i) => <mesh key={i} position={p}><sphereGeometry args={[i % 13 === 0 ? .04 : .017, 6, 5]} />
      <meshBasicMaterial color={i % 3 === 0 ? '#d0f6a7' : '#819f88'} transparent opacity={i % 13 === 0 ? 1 : .65} /></mesh>)}
    {inner.map((p, i) => <mesh key={i} position={p} rotation={[i, i, i]}><octahedronGeometry args={[i % 3 === 0 ? .115 : .035]} />
      <meshBasicMaterial color={i % 3 === 0 ? '#c8f69b' : '#568e77'} transparent opacity={.8} /></mesh>)}
    <mesh rotation={[.55,.9,.2]}><octahedronGeometry args={[.37]} /><meshBasicMaterial wireframe color="#d0f6a7" transparent opacity={.6} /></mesh>
  </group>
}

export default function Constellation() {
  return <Canvas aria-hidden="true" dpr={[1, 1.5]} camera={{position:[0,0,5.25], fov: 48}} gl={{antialias: true, alpha: true}}>
    <Sculpture />
  </Canvas>
}
