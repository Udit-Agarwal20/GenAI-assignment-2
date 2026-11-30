import { Canvas, useThree } from '@react-three/fiber'
import { useEffect, useMemo } from 'react'
import { BufferGeometry, Float32BufferAttribute } from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { Point } from '../store/types'

function Orbit() {
  const {camera, gl, invalidate} = useThree()
  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement)
    controls.addEventListener('change', () => invalidate())
    controls.minDistance = .5
    controls.maxDistance = 18
    return () => controls.dispose()
  }, [camera, gl, invalidate])
  return null
}

function Scene({points, selected, highlights, query, choose}: Props) {
  const {geometry, scale} = useMemo(() => {
    const scale = 2.4 / Math.max(.01, ...points.flatMap((p) => p.coordinates.map(Math.abs)))
    const vertices = points.flatMap((p) => p.coordinates.map((n) => n * scale))
    const colors = points.flatMap((p) => p === selected ? [1, .76, .40] :
      highlights.has(p.chunk_id) ? [.72,1,.48] : [.36,.65,.59])
    const geometry = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(vertices, 3))
      .setAttribute('color', new Float32BufferAttribute(colors, 3))
    return {geometry,scale}
  }, [points, selected, highlights])
  useEffect(() => () => geometry.dispose(), [geometry])
  return <>
    <ambientLight intensity={1} /><gridHelper args={[7,14,'#5d7668','#2d4238']} position={[0,-2.5,0]} />
    <points geometry={geometry} onClick={(event) => {if (event.index != null && points[event.index]) choose(points[event.index])}}>
      <pointsMaterial size={.1} vertexColors />
    </points>
    {query && <mesh position={[query[0] * scale,query[1] * scale,query[2] * scale]}><octahedronGeometry args={[.12]} /><meshBasicMaterial color="#ffd998" /></mesh>}
    <Orbit />
  </>
}
type Props = {points: Point[]; selected?: Point; highlights: Set<string>; query: [number, number, number] | null; choose: (point: Point) => void}
export default function VectorCanvas(props: Props) {
  return <Canvas frameloop="demand" dpr={[1,1.5]} camera={{position:[4.7,3.3,5.3], fov: 45}}
    onCreated={({raycaster}) => {if (raycaster.params.Points) raycaster.params.Points.threshold = .16}}>
    <Scene {...props} />
  </Canvas>
}
