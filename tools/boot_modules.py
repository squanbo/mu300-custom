"""Replace the paired SIPA modules in canonical MU300 boot and verify readback."""
import struct

def replace_modules(original, modules, backend):
 if set(modules)!={'sipa-core.ko','sipa_eth.ko'}:raise ValueError('Boot requires the complete SIPA pair')
 paths={'linux-modules/'+n:data for n,data in modules.items()}
 fields=backend.metadata(original,'mu300',lambda n:n in paths)
 if set(fields)!=set(paths):raise ValueError('Missing SIPA pair in canonical boot ramdisk')
 start,size,avb,avb_size,limit=backend.layout(original,'mu300')
 extra=backend.overlay({n:(data,fields[n][1]) for n,data in paths.items()})
 new_avb=(start+size+len(extra)+4095)&~4095
 if new_avb+avb_size>=limit:raise ValueError('Insufficient boot capacity for SIPA pair')
 image=bytearray(original)
 struct.pack_into('<I',image,12,size+len(extra))
 image[start+size:start+size+len(extra)]=extra
 image[start+size+len(extra):new_avb]=b'\0'*(new_avb-start-size-len(extra))
 image[new_avb:new_avb+avb_size]=original[avb:avb+avb_size]
 struct.pack_into('>QQQ',image,len(image)-64+12,new_avb,new_avb,avb_size)
 if len(image)!=len(original) or image[4096:start]!=original[4096:start]:raise ValueError('Unexpected kernel change')
 if image[start:start+size]!=original[start:start+size] or image[limit:-64]!=original[limit:-64]:raise ValueError('Unexpected original ramdisk or diagnostic change')
 after=backend.metadata(image,'mu300',lambda n:n in paths)
 if any(after[n][0]!=data for n,data in paths.items()):raise ValueError('Boot module readback mismatch')
 return bytes(image)
