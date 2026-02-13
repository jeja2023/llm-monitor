import React, { useRef, useMemo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Stars, Text, Float, MeshDistortMaterial } from '@react-three/drei';
import * as THREE from 'three';

function TransformerLayer({ position, color, label, nodes = 8 }) {
    const mesh = useRef();

    // 模拟层内神经元/注意力分布
    const particles = useMemo(() => {
        const temp = [];
        for (let i = 0; i < nodes; i++) {
            const x = (i % 4 - 1.5) * 0.8;
            const y = (Math.floor(i / 4) - 0.5) * 0.8;
            temp.push([x, y, 0]);
        }
        return temp;
    }, [nodes]);

    return (
        <group position={position}>
            {/* 层容器 */}
            <mesh ref={mesh}>
                <boxGeometry args={[4, 2, 0.2]} />
                <meshStandardMaterial color={color} transparent opacity={0.15} border={1} />
            </mesh>

            {/* 节点 */}
            {particles.map((pos, i) => (
                <mesh key={i} position={pos}>
                    <sphereGeometry args={[0.1, 16, 16]} />
                    <meshBasicMaterial color={color} />
                </mesh>
            ))}

            {/* 标签 */}
            <Text
                position={[0, 1.2, 0]}
                fontSize={0.3}
                color="white"
                anchorX="center"
                anchorY="middle"
            >
                {label}
            </Text>
        </group>
    );
}

function Connections({ startY, endY, count = 5 }) {
    const lines = useMemo(() => {
        const temp = [];
        for (let i = 0; i < count; i++) {
            const x = (Math.random() - 0.5) * 3;
            const points = [
                new THREE.Vector3(x, startY, 0),
                new THREE.Vector3(x * 0.5, (startY + endY) / 2, 0.5),
                new THREE.Vector3(x, endY, 0)
            ];
            temp.push(new THREE.CatmullRomCurve3(points));
        }
        return temp;
    }, [startY, endY, count]);

    return (
        <group>
            {lines.map((curve, i) => (
                <mesh key={i}>
                    <tubeGeometry args={[curve, 20, 0.01, 8, false]} />
                    <meshBasicMaterial color="#58a6ff" transparent opacity={0.3} />
                </mesh>
            ))}
        </group>
    );
}

function ModelScene() {
    const groupRef = useRef();

    useFrame((state) => {
        const t = state.clock.getElapsedTime();
        groupRef.current.rotation.y = Math.sin(t * 0.2) * 0.2;
    });

    return (
        <group ref={groupRef}>
            <Stars radius={100} depth={50} count={5000} factor={4} saturation={0} fade speed={1} />

            {/* 输入层 */}
            <TransformerLayer position={[0, 4, 0]} color="#58a6ff" label="输入嵌入层 (Input Embedding)" />
            <Connections startY={3.9} endY={2.1} />

            {/* Transformer Blocks */}
            {[2, 0, -2].map((y, i) => (
                <React.Fragment key={i}>
                    <TransformerLayer position={[0, y, 0]} color="#d2a8ff" label={`变换器模块 (Transformer Block) ${i + 1}`} />
                    {i < 2 && <Connections startY={y - 0.1} endY={y - 1.9} />}
                </React.Fragment>
            ))}

            <Connections startY={-2.1} endY={-3.9} />

            {/* 输出层 */}
            <TransformerLayer position={[0, -4, 0]} color="#3fb950" label="输出层 (Output Head / Softmax)" />

            <ambientLight intensity={0.5} />
            <pointLight position={[10, 10, 10]} intensity={1} />
            <spotLight position={[-10, 10, 10]} angle={0.15} penumbra={1} />
        </group>
    );
}

export default function Topology3D() {
    return (
        <div style={{ width: '100%', height: '100%', minHeight: '500px', background: '#010409', borderRadius: '12px', border: '1px solid #30363d', position: 'relative' }}>
            <Canvas camera={{ position: [0, 0, 12], fov: 45 }}>
                <color attach="background" args={['#010409']} />
                <ModelScene />
                <OrbitControls enableZoom={true} autoRotate={false} />
            </Canvas>
            <div style={{ position: 'absolute', top: '20px', left: '20px', pointerEvents: 'none' }}>
                <h3 style={{ color: '#fff', fontSize: '1rem', marginBottom: '4px' }}>模型结构拓扑 (Model Topology 3D)</h3>
                <p style={{ color: '#8b949e', fontSize: '0.8rem' }}>基于 Transformer 的架构可视化 (Architecture Visualization)</p>
            </div>
        </div>
    );
}
