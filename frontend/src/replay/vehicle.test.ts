import test from 'node:test';
import assert from 'node:assert/strict';
import {vehicleRotation} from './vehicle';
test('vehicle front +local Y maps to world east at heading zero',()=>{const rotation=vehicleRotation(0);assert.ok(Math.abs(-Math.sin(rotation)-1)<1e-10);assert.ok(Math.abs(Math.cos(rotation))<1e-10);});
test('vehicle front points screen up at world north heading',()=>{const rotation=vehicleRotation(Math.PI/2);assert.ok(Math.abs(-Math.sin(rotation))<1e-10);assert.ok(Math.abs(Math.cos(rotation)+1)<1e-10);});
test('vehicle rotation preserves full heading turns',()=>assert.ok(Math.abs((vehicleRotation(Math.PI*2)-vehicleRotation(0))+Math.PI*2)<1e-10));
