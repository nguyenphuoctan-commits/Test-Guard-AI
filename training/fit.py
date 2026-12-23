"""Train on annotated seats, splitting by entire source clip before mirroring."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from classroom import observations, Observation, ReviewModels, Forest, LABELS
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import confusion_matrix
import numpy as np
import cv2

# Each row is clip ID, seat, action, first and last keyframe (inclusive).
# V5 clips use the original numeric suffix. 4xxx and 3xxx denote V4 and V3.
SEATS = {'a':(300,900),'b':(1280,800),'c':(380,570),'d':(1130,540),
         'e':(1580,490),'f':(440,400),'g':(1030,390),'h':(500,201),
         'i':(1630,850),'j':(1450,500),'k':(580,530),'l':(1690,470),'m':(1250,165),'n':(1340,242),'o':(1450,322)}
VALID = {51,82,88,99,108,115,128,4050,4115}
EXCLUDED = {35,47,59,96,111,106,56,86,101,121,122,76,81,118,71}
examples = []
def add(clip,seat,label,first,last,step=1):
    assert clip not in EXCLUDED
    examples.extend((clip,seat,label,i) for i in range(first,last+1,step))

for n in (36,40,45,51,61,65,93,100):
    for s in 'ab':
        add(n,s,0,1,14,2)
for n in (36,45,51,65,80,97,119,124,127):
    for s in 'cdefgh':
        add(n,s,0,1,13,4)
for n in (36,40,45,61,65,80,83,85,87,89,90):
    for s in "mno":
        add(n,s,0,2,12,2)
for n,start,end in [(40,2,9),(93,16,23),(100,3,14),(61,10,22),(65,5,13)]:
    add(n,"b",0,start,end,2)
for n in (4040,4045,4050,4070):
    for s in 'ijk':
        add(n,s,0,3,20,3)
for n in (78,80,82,83,84,85,87,88,89,90,91):
    add(n,'a',0,3,12,3)
for n,start,end in [(78,1,4),(80,1,28),(82,1,19),(83,1,30),(84,1,13),(85,1,31),
                    (87,1,17),(88,1,18),(89,1,14),(90,1,21),(91,1,11)]:
    add(n,'b',4,start,end)
add(4060,'i',4,1,10)
add(4090,'i',4,1,14)
for n,s,start,end in [
    (78,'b',12,21),(93,'b',10,14),(98,'a',1,5),(107,'b',4,6),(108,'a',3,7),
    (108,'b',3,7),(110,'b',8,11),(112,'b',4,7),(117,'b',4,6),
    (119,'a',10,17),(119,'b',8,12),(120,'a',8,13),(120,'b',16,21),
    (124,'b',7,13),(127,'b',14,20),(128,'b',6,12),(129,'b',8,16)]:
    add(n,s,1,start,end)
for n,s,start,end in [
    (97,'b',2,5),(98,'a',6,8),(102,'a',2,6),(107,'b',7,10),(110,'a',9,12),
    (114,'b',16,19),(115,'b',3,6),(117,'b',7,10),(120,'a',1,3),
    (120,'b',4,7),(120,'a',24,26),(126,'a',1,2),(127,'a',20,22)]:
    add(n,s,2,start,end)
for n,s,start,end in [
    (58,'b',1,2),(61,'b',1,2),(97,'b',6,9),(98,'b',8,15),(98,'a',10,17),
    (99,'a',1,7),(102,'a',8,15),(102,'b',2,5),(102,'b',9,15),
    (104,'d',1,5),(105,'a',7,11),(107,'d',6,13),(107,'b',10,13),
    (109,'a',5,9),(110,'a',22,25),(114,'b',19,21),(127,'b',15,17),
    (4115,'k',6,12),(3035,'l',2,8)]:
    add(n,s,3,start,end)

def dataset(root):
    X,Y,ids = [],[],[]
    for clip,seat,label,k in sorted(examples):
        file = root/str(clip)/f'{k:03d}.npy'
        obs = observations(np.load(file))
        target = np.array(SEATS[seat])
        person = min(obs,key=lambda p:np.linalg.norm(p.center-target))
        if np.linalg.norm(person.center-target)>195:
            continue
        image = cv2.imread(str(file.with_suffix('.jpg')))
        X.append(person.features(image)); Y.append(label); ids.append(clip)
        if clip in VALID:
            continue
        row = np.r_[person.box,person.conf,person.joints.ravel()]
        mirrored = row[5:].reshape(17,3)
        mirrored[:,0] = image.shape[1]-1-mirrored[:,0]
        mirrored[1:] = mirrored[1:].reshape(8,2,3)[:,::-1].reshape(16,3).copy()
        X.append(Observation(row).features(cv2.flip(image,1))); Y.append(label); ids.append(clip)
    return np.array(X),np.array(Y),np.array(ids)


def fit(x,y,output):
    model = ExtraTreesClassifier(n_estimators=80,min_samples_leaf=2,max_depth=14,
                                 max_features=.17,random_state=120,class_weight='balanced')
    model.fit(x,y)
    trees = [e.tree_ for e in model.estimators_]
    roots = np.cumsum([0]+[t.node_count for t in trees[:-1]]).astype('i')
    values = np.concatenate([t.value[:,0,:] for t in trees])
    np.savez_compressed(output, roots=roots,
        feature=np.concatenate([t.feature for t in trees]).astype('i'),
        threshold=np.concatenate([t.threshold for t in trees]),
        left=np.concatenate([t.children_left+r for t,r in zip(trees,roots)]).astype('i'),
        right=np.concatenate([t.children_right+r for t,r in zip(trees,roots)]).astype('i'),
        probs=(values/values.sum(axis=1,keepdims=True)).astype('f'))
    np.testing.assert_allclose(model.predict_proba(x),Forest(output).predict(x),atol=2e-6)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    cv2.setNumThreads(1)
    X,Y,ids = dataset(root)
    test = np.isin(ids,list(VALID))
    assets = Path(__file__).resolve().parents[1]/'assets'
    fit(X[~test],(Y[~test]==4).astype(int),assets/'phone.npz')
    action = ~test & (Y!=4)
    fit(X[action],Y[action],assets/'action.npz')
    scores = ReviewModels().scores(X[test])
    print('clips',len(set(ids[~test])),len(set(ids[test])))
    print('train incl mirrors',np.bincount(Y[~test]),'validation',np.bincount(Y[test]))
    print(LABELS)
    print(confusion_matrix(Y[test],scores.argmax(axis=1)))
    print('phone binary',confusion_matrix(Y[test]==4,scores[:,4]>=.5))
