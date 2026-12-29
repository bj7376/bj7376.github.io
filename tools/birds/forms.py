"""Species anatomy (1 unit = body length ~10 cm after normalisation).

Bind pose: +x forward, +y up, +z the bird's right. Ground at y = 0.
Every species is an override of DEFAULT, so all twelve share one topology.
"""
import copy
import numpy as np

AX = np.deg2rad(24.0)                       # body axis inclination

DEFAULT = dict(
    body=dict(c=(0.0, 0.352), r=(0.318, 0.203, 0.192)),
    breast=dict(at=0.125, up=0.018, r=(0.19, 0.19, 0.182)),
    rump=dict(at=-0.25, up=0.050, r=(0.19, 0.082, 0.094)),
    neck=dict(c=(0.158, 0.528), r=(0.15, 0.146, 0.136), rot=40),
    head=dict(c=(0.235, 0.632), r=(0.136, 0.126, 0.121), rot=0),
    brow=dict(c=(0.30, 0.655), r=(0.085, 0.07, 0.078), rot=-12),    # forehead / lores
    cheek=0.0,
    crest=0.0,
    k=0.075,
    bill=dict(len=0.105, depth=0.046, width=0.044, culmen=1.7, hook=0.10, tilt=-7, gonys=1.5),
    eye=dict(at=(0.46, 0.13), r=0.0305),
    tail=dict(len=0.50, width=0.056, angle=17, shape="square", spread=0.17),
    wing=1.0,                               # folded-wing length scale
    leg=dict(tarsus=0.19, tibia=0.15, r=0.0100, toe=0.112, hipx=0.0),
)

def F(**kw):
    d = copy.deepcopy(DEFAULT)
    for k, v in kw.items():
        if isinstance(v, dict): d[k].update(v)
        else: d[k] = v
    return d

FORMS = {
    # round puffball, almost no neck, tiny bill, tail longer than the body
    "long-tailed-tit": F(
        body=dict(c=(0.0, 0.362), r=(0.30, 0.208, 0.204)), breast=dict(at=0.10, up=0.02, r=(0.19, 0.195, 0.192)),
        neck=dict(c=(0.142, 0.522), r=(0.16, 0.165, 0.155)), head=dict(c=(0.214, 0.622), r=(0.143, 0.138, 0.137)),
        brow=dict(c=(0.268, 0.63), r=(0.08, 0.08, 0.085)), k=0.09,
        bill=dict(len=0.052, depth=0.034, width=0.03, culmen=1.35, hook=0.16, tilt=-14),
        eye=dict(at=(0.50, 0.10), r=0.0281), tail=dict(len=0.98, width=0.05, angle=9, shape="graduated", spread=0.10),
        wing=0.9, leg=dict(tarsus=0.18, r=0.0088, toe=0.10)),
    "parrotbill": F(
        body=dict(c=(0.0, 0.358), r=(0.305, 0.198, 0.194)), breast=dict(at=0.11, up=0.016, r=(0.185, 0.186, 0.182)),
        neck=dict(c=(0.148, 0.528), r=(0.155, 0.158, 0.146)), head=dict(c=(0.222, 0.626), r=(0.139, 0.134, 0.131)),
        brow=dict(c=(0.285, 0.645), r=(0.082, 0.082, 0.082)), k=0.085,
        bill=dict(len=0.064, depth=0.068, width=0.054, culmen=2.9, hook=0.34, tilt=-12, gonys=2.0),
        eye=dict(at=(0.46, 0.12), r=0.0292), tail=dict(len=0.72, width=0.052, angle=11, shape="graduated", spread=0.12),
        wing=0.82, leg=dict(tarsus=0.21, r=0.0104)),
    "japanese-tit": F(tail=dict(len=0.56)),
    "varied-tit": F(
        body=dict(r=(0.325, 0.2, 0.192)), head=dict(r=(0.138, 0.127, 0.124)), k=0.08,
        bill=dict(len=0.118, depth=0.048, width=0.044), tail=dict(len=0.47)),
    "marsh-tit": F(
        body=dict(r=(0.318, 0.19, 0.182)), head=dict(r=(0.135, 0.127, 0.121)),
        bill=dict(len=0.086, depth=0.042, width=0.038), tail=dict(len=0.52)),
    # longer, sleeker, flat-crowned finch
    "brambling": F(
        body=dict(c=(-0.005, 0.348), r=(0.352, 0.188, 0.178)), breast=dict(at=0.145, r=(0.195, 0.176, 0.17)),
        head=dict(c=(0.243, 0.618), r=(0.139, 0.119, 0.114)), brow=dict(c=(0.312, 0.628), r=(0.085, 0.066, 0.07), rot=-18), k=0.068,
        bill=dict(len=0.13, depth=0.078, width=0.07, culmen=1.12, hook=0.0, tilt=-9, gonys=1.1),
        eye=dict(at=(0.42, 0.10), r=0.0281), tail=dict(len=0.55, shape="forked", width=0.054), wing=1.08,
        leg=dict(tarsus=0.18)),
    "coal-tit": F(
        body=dict(r=(0.30, 0.19, 0.182)), breast=dict(at=0.115), neck=dict(r=(0.145, 0.155, 0.14)),
        head=dict(c=(0.228, 0.63), r=(0.142, 0.132, 0.128)), crest=0.0, tuft=True, k=0.08,
        bill=dict(len=0.088, depth=0.034, width=0.032, culmen=1.35), eye=dict(r=0.0307), tail=dict(len=0.42), leg=dict(tarsus=0.175)),
    "tree-sparrow": F(
        body=dict(c=(-0.002, 0.35), r=(0.335, 0.196, 0.19)), neck=dict(r=(0.145, 0.15, 0.138)),
        head=dict(c=(0.238, 0.622), r=(0.142, 0.126, 0.124)), brow=dict(c=(0.31, 0.635), r=(0.088, 0.07, 0.076), rot=-14),
        bill=dict(len=0.112, depth=0.076, width=0.068, culmen=1.75, hook=0.06, tilt=-11, gonys=1.4),
        eye=dict(at=(0.42, 0.11), r=0.0286), tail=dict(len=0.48, shape="notched"), leg=dict(tarsus=0.18)),
    # deep-billed, bull-necked grosbeaks
    "chinese-grosbeak": F(
        body=dict(c=(-0.004, 0.352), r=(0.35, 0.196, 0.188)), neck=dict(c=(0.145, 0.525), r=(0.155, 0.158, 0.146)),
        head=dict(c=(0.238, 0.632), r=(0.153, 0.136, 0.132)), brow=dict(c=(0.318, 0.642), r=(0.09, 0.083, 0.086), rot=-10), k=0.08,
        bill=dict(len=0.172, depth=0.128, width=0.108, culmen=1.55, hook=0.03, tilt=-9, gonys=1.35),
        eye=dict(at=(0.43, 0.13), r=0.0292), tail=dict(len=0.55, shape="forked"), wing=1.1, leg=dict(tarsus=0.175)),
    "yellow-bellied-tit": F(
        body=dict(r=(0.302, 0.19, 0.182)), breast=dict(at=0.115), neck=dict(r=(0.143, 0.152, 0.138)),
        head=dict(c=(0.228, 0.628), r=(0.139, 0.13, 0.126)), k=0.08,
        bill=dict(len=0.08, depth=0.036, width=0.034, culmen=1.45), eye=dict(r=0.0302), tail=dict(len=0.40), leg=dict(tarsus=0.175)),
    "yellow-breasted-bunting": F(
        body=dict(c=(-0.008, 0.346), r=(0.352, 0.186, 0.176)), breast=dict(at=0.145, r=(0.194, 0.174, 0.168)),
        head=dict(c=(0.245, 0.618), r=(0.136, 0.117, 0.112)), brow=dict(c=(0.31, 0.625), r=(0.085, 0.062, 0.068), rot=-20), k=0.066,
        bill=dict(len=0.115, depth=0.064, width=0.056, culmen=1.15, hook=0.0, tilt=-10, gonys=1.3),
        eye=dict(at=(0.40, 0.11), r=0.0276), tail=dict(len=0.56, shape="forked", width=0.054), leg=dict(tarsus=0.19)),
    "hawfinch": F(
        body=dict(c=(0.0, 0.356), r=(0.332, 0.203, 0.198)), breast=dict(at=0.135, up=0.016, r=(0.198, 0.19, 0.188)),
        neck=dict(c=(0.142, 0.53), r=(0.165, 0.17, 0.16)), head=dict(c=(0.23, 0.643), r=(0.161, 0.147, 0.144)),
        brow=dict(c=(0.312, 0.652), r=(0.092, 0.092, 0.096), rot=-8), k=0.085,
        bill=dict(len=0.168, depth=0.142, width=0.122, culmen=1.7, hook=0.02, tilt=-8, gonys=1.45),
        eye=dict(at=(0.42, 0.12), r=0.0292), tail=dict(len=0.33, shape="notched", width=0.062), leg=dict(tarsus=0.17)),
}
ORDER = list(FORMS)
