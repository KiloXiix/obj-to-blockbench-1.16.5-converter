import json
import os
import math
from collections import defaultdict
from PySide6.QtGui import QImage

class ObjParser:
    def __init__(self):
        self.vertices = []
        self.tex_coords = []
        self.normals = []
        self.faces = []

    def parse(self, file_path):
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        self.vertices = []
        self.tex_coords = []
        self.normals = []
        self.faces = []

        with open(file_path, 'r') as f:
            for line in f:
                if line.startswith('#'): continue
                parts = line.strip().split()
                if not parts: continue

                if parts[0] == 'v':
                    self.vertices.append([float(x) for x in parts[1:4]])
                elif parts[0] == 'vt':
                    self.tex_coords.append([float(x) for x in parts[1:3]])
                elif parts[0] == 'vn':
                    self.normals.append([float(x) for x in parts[1:4]])
                elif parts[0] == 'f':
                    face = []
                    for v in parts[1:]:
                        indices = [int(x) if x else None for x in v.split('/')]
                        face.append(indices)
                    self.faces.append(face)

class MtlParser:
    def __init__(self):
        self.materials = {}

    def parse(self, file_path):
        self.materials = {}
        if not os.path.exists(file_path):
            return 
            
        current_mtl = None
        with open(file_path, 'r') as f:
            for line in f:
                parts = line.strip().split()
                if not parts: continue
                
                if parts[0] == 'newmtl':
                    current_mtl = parts[1]
                    self.materials[current_mtl] = {}
                elif parts[0] == 'map_Kd' and current_mtl:
                    texture_path = parts[1]
                    self.materials[current_mtl]['texture'] = os.path.basename(texture_path)

class BlockbenchConverter:
    def __init__(self):
        self.obj_parser = ObjParser()
        self.mtl_parser = MtlParser()
        self.SCALE = 16.0
        self.EPSILON = 0.001

    def convert(self, obj_path, mtl_path=None, texture_path=None):
        self.obj_parser.parse(obj_path)
        if mtl_path:
            self.mtl_parser.parse(mtl_path)

        if not self.obj_parser.vertices:
            return "{}"

        # Calculate bounds and apply transformations
        xs = [v[0] for v in self.obj_parser.vertices]
        ys = [v[1] for v in self.obj_parser.vertices]
        zs = [v[2] for v in self.obj_parser.vertices]
        
        min_x, max_x = min(xs) * self.SCALE, max(xs) * self.SCALE
        min_y, max_y = min(ys) * self.SCALE, max(ys) * self.SCALE
        min_z, max_z = min(zs) * self.SCALE, max(zs) * self.SCALE

        # Center at 8, 0, 8 for blockbench
        offset_x = 8.0 - (min_x + max_x) / 2
        offset_z = 8.0 - (min_z + max_z) / 2
        offset_y = 0.0 - min_y

        # Get texture info
        tex_width, tex_height = 16, 16
        texture_name = "texture"
        if texture_path and os.path.exists(texture_path):
            image = QImage(texture_path)
            if not image.isNull():
                tex_width = image.width()
                tex_height = image.height()
                texture_name = os.path.basename(texture_path)

        # Process each face individually
        elements = []
        processed_faces = set()
        
        for i, face in enumerate(self.obj_parser.faces):
            if i in processed_faces:
                continue
                
            element = self.process_single_face(face, i, offset_x, offset_y, offset_z, tex_width, tex_height)
            if element:
                elements.append(element)
                processed_faces.add(i)

        output_json = {
            "credit": "KiloXiix",
            "texture_size": [tex_width, tex_height],
            "textures": {
                "0": texture_name
            },
            "elements": elements,
            "display": {
                "thirdperson_righthand": {
                    "rotation": [75, 45, 0],
                    "translation": [0, 2.5, 0],
                    "scale": [0.375, 0.375, 0.375]
                },
                "gui": {
                    "rotation": [30, 225, 0],
                    "translation": [0, 0, 0],
                    "scale": [0.625, 0.625, 0.625]
                }
            }
        }
        
        return json.dumps(output_json, indent=4)

    def process_single_face(self, face, face_idx, offset_x, offset_y, offset_z, tex_width, tex_height):
        """Process a single face into a Blockbench element"""
        face_verts = []
        face_uvs = []
        
        for v_idx in face:
            idx = v_idx[0] - 1
            if idx < len(self.obj_parser.vertices):
                vx = self.obj_parser.vertices[idx][0] * self.SCALE + offset_x
                vy = self.obj_parser.vertices[idx][1] * self.SCALE + offset_y
                vz = self.obj_parser.vertices[idx][2] * self.SCALE + offset_z
                face_verts.append([vx, vy, vz])
            
            if len(v_idx) > 1 and v_idx[1] is not None:
                uv_idx = v_idx[1] - 1
                if uv_idx < len(self.obj_parser.tex_coords):
                    face_uvs.append(self.obj_parser.tex_coords[uv_idx])

        if not face_verts or len(face_verts) < 3:
            return None

        # Calculate face normal
        normal = self.calculate_normal(face_verts[0], face_verts[1], face_verts[2])
        
        # Detect rotation
        rotation_data = self.detect_rotation(normal, face_verts)
        
        # Transform to local space if rotated
        if rotation_data:
            local_verts = [self.rotate_point_inverse(v, rotation_data['origin'], 
                                                     rotation_data['axis'], 
                                                     rotation_data['angle']) 
                          for v in face_verts]
            local_normal = self.calculate_normal(local_verts[0], local_verts[1], local_verts[2])
        else:
            local_verts = face_verts
            local_normal = normal
        
        # Get exact bounding box 
        bbox = self.get_exact_bbox(local_verts, local_normal)
        
        # Determine if this is a flat face
        thickness = [
            bbox['max'][0] - bbox['min'][0],
            bbox['max'][1] - bbox['min'][1],
            bbox['max'][2] - bbox['min'][2]
        ]
        
        is_flat = any(abs(t) < 0.001 for t in thickness)
        
        # Determine dominant face direction
        dominant_face = self.get_dominant_face(local_normal)
        
        # Calculate UVs - pass face info for better mapping
        uv_data = self.calculate_uvs_advanced(face_uvs, local_verts, dominant_face, tex_width, tex_height)
        
        # Build element
        element = self.build_element(face_idx, bbox, dominant_face, uv_data, is_flat, rotation_data)
        
        return element

    def calculate_normal(self, v1, v2, v3):
        """Calculate face normal from three vertices"""
        ux, uy, uz = v2[0]-v1[0], v2[1]-v1[1], v2[2]-v1[2]
        vx, vy, vz = v3[0]-v1[0], v3[1]-v1[1], v3[2]-v1[2]
        
        nx = uy*vz - uz*vy
        ny = uz*vx - ux*vz
        nz = ux*vy - uy*vx
        
        length = math.sqrt(nx*nx + ny*ny + nz*nz)
        if length > 0:
            return [nx/length, ny/length, nz/length]
        return [0, 1, 0]

    def detect_rotation(self, normal, vertices):
        """Detect if face needs rotation - very conservative"""
        nx, ny, nz = normal
        
        # Check if already axis-aligned ( > 97% aligned)
        abs_n = [abs(nx), abs(ny), abs(nz)]
        max_component = max(abs_n)
        
        if max_component > 0.97:
            return None
        
        # Calculate center
        cx = sum(v[0] for v in vertices) / len(vertices)
        cy = sum(v[1] for v in vertices) / len(vertices)
        cz = sum(v[2] for v in vertices) / len(vertices)
        origin = [cx, cy, cz]
        
        # Try rotations
        best_rotation = None
        best_alignment = max_component
        
        for axis in ['x', 'y', 'z']:
            for angle in [-45, -22.5, 22.5, 45]:
                rotated_normal = self.rotate_vector(normal, axis, angle)
                abs_rn = [abs(rotated_normal[0]), abs(rotated_normal[1]), abs(rotated_normal[2])]
                alignment = max(abs_rn)
                
                if alignment > best_alignment + 0.05:
                    best_alignment = alignment
                    best_rotation = {
                        'origin': origin,
                        'axis': axis,
                        'angle': angle
                    }
        
        # Only use if achieves > 95% alignment
        if best_rotation and best_alignment > 0.95:
            return best_rotation
        
        return None

    def rotate_vector(self, vec, axis, angle_deg):
        """Rotate a vector around an axis"""
        angle = math.radians(angle_deg)
        s = math.sin(angle)
        c = math.cos(angle)
        
        x, y, z = vec
        
        if axis == 'x':
            return [x, y*c - z*s, y*s + z*c]
        elif axis == 'y':
            return [x*c + z*s, y, -x*s + z*c]
        elif axis == 'z':
            return [x*c - y*s, x*s + y*c, z]
        
        return vec

    def rotate_point_inverse(self, point, origin, axis, angle):
        """Rotate point by -angle"""
        x = point[0] - origin[0]
        y = point[1] - origin[1]
        z = point[2] - origin[2]
        
        rad = math.radians(-angle)
        s = math.sin(rad)
        c = math.cos(rad)
        
        if axis == 'x':
            ny = y*c - z*s
            nz = y*s + z*c
            return [x + origin[0], ny + origin[1], nz + origin[2]]
        elif axis == 'y':
            nx = x*c + z*s
            nz = -x*s + z*c
            return [nx + origin[0], y + origin[1], nz + origin[2]]
        elif axis == 'z':
            nx = x*c - y*s
            ny = x*s + y*c
            return [nx + origin[0], ny + origin[1], z + origin[2]]
        
        return point

    def get_exact_bbox(self, vertices, normal):
        """Get exact bounding box, forcing 0 thickness for nearly-flat faces"""
        xs = [v[0] for v in vertices]
        ys = [v[1] for v in vertices]
        zs = [v[2] for v in vertices]
        
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        min_z, max_z = min(zs), max(zs)
        
        # Check which axis is most aligned with normal (this is the thin dimension)
        abs_n = [abs(normal[0]), abs(normal[1]), abs(normal[2])]
        max_idx = abs_n.index(max(abs_n))
        
        # If the thickness in the normal direction is small, force it to 0
        thickness_x = max_x - min_x
        thickness_y = max_y - min_y
        thickness_z = max_z - min_z
        
        # Force 0 thickness if < 1 pixel in the normal direction
        if max_idx == 0 and thickness_x < 1.0:  # X-aligned (east/west face)
            avg = (min_x + max_x) / 2
            min_x = max_x = avg
        elif max_idx == 1 and thickness_y < 1.0:  # Y-aligned (up/down face)
            avg = (min_y + max_y) / 2
            min_y = max_y = avg
        elif max_idx == 2 and thickness_z < 1.0:  # Z-aligned (north/south face)
            avg = (min_z + max_z) / 2
            min_z = max_z = avg
        
        return {
            'min': [min_x, min_y, min_z],
            'max': [max_x, max_y, max_z]
        }

    def get_dominant_face(self, normal):
        """Determine dominant face direction"""
        nx, ny, nz = normal
        abs_n = [abs(nx), abs(ny), abs(nz)]
        max_idx = abs_n.index(max(abs_n))
        
        if max_idx == 0:
            return "east" if nx > 0 else "west"
        elif max_idx == 1:
            return "up" if ny > 0 else "down"
        else:
            return "south" if nz > 0 else "north"

    def calculate_uvs(self, face_uvs, tex_width, tex_height):
        """Calculate UV coordinates"""
        if not face_uvs:
            return [0, 0, tex_width, tex_height]
        
        u_vals = [uv[0] for uv in face_uvs]
        v_vals = [1.0 - uv[1] for uv in face_uvs]
        
        min_u, max_u = min(u_vals), max(u_vals)
        min_v, max_v = min(v_vals), max(v_vals)
        
        return [
            min_u * tex_width,
            min_v * tex_height,
            max_u * tex_width,
            max_v * tex_height
        ]
    
    def calculate_uvs_advanced(self, face_uvs, vertices, dominant_face, tex_width, tex_height):
        """Calculate UV coordinates with proper orientation"""
        if not face_uvs or len(face_uvs) < 3:
            return self.calculate_uvs(face_uvs, tex_width, tex_height)
        
        # Get UV bounds
        u_vals = [uv[0] for uv in face_uvs]
        v_vals = [uv[1] for uv in face_uvs]  # Keep original V
        
        min_u, max_u = min(u_vals), max(u_vals)
        min_v, max_v = min(v_vals), max(v_vals)
        
        # Flip V for Minecraft coordinate system
        min_v_flipped = 1.0 - max_v
        max_v_flipped = 1.0 - min_v
        
        # Scale to texture coordinates
        uv_box = [
            min_u * tex_width,
            min_v_flipped * tex_height,
            max_u * tex_width,
            max_v_flipped * tex_height
        ]
        
        return uv_box

    def build_element(self, idx, bbox, dominant_face, uv_data, is_flat, rotation_data):
        """Build the element JSON"""
        opposite_faces = {
            "north": "south", "south": "north",
            "east": "west", "west": "east",
            "up": "down", "down": "up"
        }
        
        opposite_face = opposite_faces[dominant_face]
        
        faces_def = {}
        
        if is_flat:
            # Only define the 2 main faces for flat elements
            faces_def[dominant_face] = {"uv": uv_data, "texture": "#0"}
            faces_def[opposite_face] = {"uv": uv_data, "texture": "#0"}
        else:
            # Define all faces with edge UVs for 3D elements
            edge_uvs = self.get_edge_uvs(uv_data, dominant_face)
            
            for direction in ["north", "east", "south", "west", "up", "down"]:
                if direction == dominant_face or direction == opposite_face:
                    faces_def[direction] = {"uv": uv_data, "texture": "#0"}
                else:
                    faces_def[direction] = {"uv": edge_uvs.get(direction, [0,0,0,0]), "texture": "#0"}
        
        # Only apply z-fighting offset to the center position, not the size
        # This shifts the entire element slightly without changing dimensions
        offset = (idx % 1000) * 0.00001
        center = [
            (bbox['min'][0] + bbox['max'][0]) / 2,
            (bbox['min'][1] + bbox['max'][1]) / 2,
            (bbox['min'][2] + bbox['max'][2]) / 2
        ]
        size = [
            bbox['max'][0] - bbox['min'][0],
            bbox['max'][1] - bbox['min'][1],
            bbox['max'][2] - bbox['min'][2]
        ]
        
        # Apply offset to center, then reconstruct bbox
        center_offset = [center[0] + offset, center[1] + offset, center[2] + offset]
        bbox_adjusted = {
            'min': [
                center_offset[0] - size[0] / 2,
                center_offset[1] - size[1] / 2,
                center_offset[2] - size[2] / 2
            ],
            'max': [
                center_offset[0] + size[0] / 2,
                center_offset[1] + size[1] / 2,
                center_offset[2] + size[2] / 2
            ]
        }
        
        element = {
            "name": f"element_{idx}",
            "from": bbox_adjusted['min'],
            "to": bbox_adjusted['max'],
            "faces": faces_def
        }
        
        if rotation_data:
            element["rotation"] = {
                "origin": rotation_data['origin'],
                "axis": rotation_data['axis'],
                "angle": rotation_data['angle']
            }
        
        return element

    def get_edge_uvs(self, main_uv, dominant_face):
        """Get UV coordinates for edge faces"""
        u_min, v_min, u_max, v_max = main_uv
        
        edge_uvs = {}
        
        # Use thin strips from the main UV
        if dominant_face in ["up", "down"]:
            edge_uvs["north"] = [u_min, v_min, u_max, v_min + 0.5]
            edge_uvs["south"] = [u_min, v_max - 0.5, u_max, v_max]
            edge_uvs["east"] = [u_max - 0.5, v_min, u_max, v_max]
            edge_uvs["west"] = [u_min, v_min, u_min + 0.5, v_max]
        elif dominant_face in ["north", "south"]:
            edge_uvs["up"] = [u_min, v_min, u_max, v_min + 0.5]
            edge_uvs["down"] = [u_min, v_max - 0.5, u_max, v_max]
            edge_uvs["east"] = [u_max - 0.5, v_min, u_max, v_max]
            edge_uvs["west"] = [u_min, v_min, u_min + 0.5, v_max]
        elif dominant_face in ["east", "west"]:
            edge_uvs["up"] = [u_min, v_min, u_max, v_min + 0.5]
            edge_uvs["down"] = [u_min, v_max - 0.5, u_max, v_max]
            edge_uvs["north"] = [u_min, v_min, u_min + 0.5, v_max]
            edge_uvs["south"] = [u_max - 0.5, v_min, u_max, v_max]
        
        return edge_uvs

class MarkovChainOptimizer:
    """Placeholder for future optimization if I want to use Markov Chains Later"""
    def __init__(self):
        self.states = {}

    def train(self, data):
        pass

    def predict_next_state(self, current_state):
        return current_state