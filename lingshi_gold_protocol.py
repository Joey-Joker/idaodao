"""Native single-refine preview/confirmation body codecs, CPU verified."""
import struct
from lingshi_protocol import item

def request_body(container,slot,multi=False):
    return struct.pack('>iiB',container,slot,int(multi))

def notify_body(container,slot,multi,guid,extension,ret=0):
    return struct.pack('>iiiBQ',ret,container,slot,int(multi),guid)+item(extension)

def confirm_body(container,slot,use_new):
    return struct.pack('>iiB',container,slot,int(use_new))

def result_body(container,slot,use_new,guid,ret=0):
    return struct.pack('>iiiBQ',ret,container,slot,int(use_new),guid)
