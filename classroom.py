"""Seat-local visual evidence. Scores are votes, not probabilities of misconduct."""
from pathlib import Path
import cv2
import numpy as np

LABELS = ('Neutral', 'Head turn', 'Hand signal', 'Paper handling', 'Phone')


class Observation:
    def __init__(self, row):
        self.box = row[:4].astype(float)
        self.conf = float(row[4])
        self.joints = row[5:].reshape(17, 3).astype(float)
        self.center = self.joints[5:7, :2].mean(axis=0)
        self.scale = max(np.linalg.norm(self.joints[5, :2]-self.joints[6, :2]),
                         .30*(row[3]-row[1]), 1.)
        self.xy = (self.joints[:, :2]-self.center)/self.scale
        self.score = self.joints[:, 2]
        self.valid = self.score[5:7].min() > .40 and self.scale > 16
        self.tid = None

    def patch(self, im, point, radius, size):
        # Sample only this seat's neighborhood, using shoulder width as unit.
        r = self.scale * radius
        x, y = self.center + point * self.scale
        matrix = np.array([[2*r/size, 0, x-r], [0, 2*r/size, y-r]])
        return cv2.warpAffine(im, matrix, (size, size), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)

    def features(self, im):
        p, c = self.xy, self.score
        head = p[0]
        wrists = p[9:11]
        # Facial landmark visibility and lateral displacement approximate head orientation.
        pose = [*head, *c[:11], abs(c[1]-c[2]), abs(c[3]-c[4]),
                abs(head[0]), abs(p[1,0]-p[2,0]), abs(p[5,1]-p[6,1]),
                *p[7:11].ravel(), *np.abs(p[7:11,0]),
                np.linalg.norm(wrists[0]-wrists[1]),
                *np.linalg.norm(wrists-head,axis=1),
                np.min(wrists[:,1]), np.max(np.abs(wrists[:,0]))]
        # Grayscale avoids using ink or sticky-note color as a phone label.
        texture = []
        for point, radius in ((wrists.mean(axis=0),.48), (wrists[0],.39),
                              (wrists[1],.39), (np.array([0.,.7]),.92)):
            patch = self.patch(im, np.clip(point,-1.6,1.6),radius,48)
            gray = cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY)
            edges = cv2.Sobel(gray,cv2.CV_32F,1,0)
            vertical = cv2.Sobel(gray,cv2.CV_32F,0,1)
            for field in (gray, np.abs(edges), np.abs(vertical)):
                texture.extend(cv2.resize(field,(5,5),interpolation=cv2.INTER_AREA).ravel())
            texture.extend([np.mean(gray<65), np.mean(gray>185), gray.std()])
        return np.asarray(pose+texture, np.float32)


def observations(rows):
    result = []
    for row in rows:
        obs = Observation(row)
        if obs.valid:
            result.append(obs)
    return result


class Forest:
    """Evaluate an exported ExtraTrees classifier with only NumPy."""
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as data:
            self.features, self.thresholds, self.left, self.right, self.probs, self.roots = (
                data[key] for key in ('feature','threshold','left','right','probs','roots'))

    def predict(self, x):
        nodes = np.tile(self.roots,(len(x),1))
        index = np.arange(len(x))[:,None]
        while True:
            features = self.features[nodes]
            if (features < 0).all():
                return self.probs[nodes].mean(axis=1)
            branch = x[index,features] <= self.thresholds[nodes]
            nodes = np.where(features < 0, nodes, np.where(branch,self.left[nodes],self.right[nodes]))


class ReviewModels:
    def __init__(self):
        assets = Path(__file__).parent/'assets'
        self.phone = Forest(assets/'phone.npz')
        self.action = Forest(assets/'action.npz')

    def scores(self, features):
        generic = self.action.predict(features)
        phone = self.phone.predict(features)[:,1:2]
        return np.column_stack([generic * (1-phone),phone])


class SeatMap:
    """Assign an ID to a stationary desk, not a biometric identity."""
    def __init__(self):
        self.seats = {}
        self.serial = 0

    def update(self, people):
        links = []
        for index, obs in enumerate(people):
            for tid, (anchor, width) in self.seats.items():
                delta = (obs.center-anchor) / width
                cost = np.hypot(delta[0],delta[1]*1.35)
                if cost < 1.02 and .35 < obs.scale/width < 2.3:
                    links.append((cost, index, tid))
        used = set()
        for cost, index, tid in sorted(links):
            person = people[index]
            if person.tid is not None or tid in used:
                continue
            person.tid = tid
            used.add(tid)
            anchor, width = self.seats[tid]
            if cost < .55:
                self.seats[tid] = (.96*anchor+.04*person.center, .96*width+.04*person.scale)
        for person in people:
            if person.tid is not None or person.conf < .45:
                continue
            if any(np.linalg.norm((person.center-a)/w) < .65 for a,w in self.seats.values()):
                continue
            self.serial += 1
            person.tid = self.serial
            self.seats[self.serial] = (person.center.copy(), person.scale)
        return [p for p in people if p.tid is not None]


def paper_links(im, people):
    """Detect adjacent seats reaching toward one another across a light sheet."""
    result = {}
    for i,a in enumerate(people):
        for b in people[i+1:]:
            width = (a.scale+b.scale)/2
            distance = np.linalg.norm(a.center-b.center)/width
            if not 1.25 < distance < 7.5:
                continue
            for u in (9,10):
                if a.score[u] < .35:
                    continue
                A = a.joints[u,:2]
                for v in (9,10):
                    if b.score[v] < .35:
                        continue
                    B = b.joints[v,:2]
                    gap = np.linalg.norm(A-B)/width
                    if gap > 2.5 or (gap > 1.15 and min(np.linalg.norm(a.xy[u]), np.linalg.norm(b.xy[v])) < 1.35):
                        continue
                    # Both wrists should be closer to the opposite seat than their shoulders.
                    if max(np.linalg.norm(A-b.center),np.linalg.norm(B-a.center)) > (distance-.30)*width:
                        continue
                    if max(np.linalg.norm(a.xy[u]),np.linalg.norm(b.xy[v])) < 1.05:
                        continue
                    patch = a.patch(im, ((A+B)/2-a.center)/a.scale, max(.49, gap*.48)*width/a.scale,48)
                    white = (patch.min(axis=2)>150) & (np.ptp(patch,axis=2)<55)
                    if white.mean() > .065:
                        score = min(.98, .55+.35*float(white.mean())+.10*max(0,1-gap))
                        result[a.tid] = result[b.tid] = score
    return result


class Classroom:
    def __init__(self, models):
        self.models = models
        self.map = SeatMap()

    def analyze(self, frame, rows, show_raw=False):
        people = self.map.update(observations(rows))
        if not people:
            return [],[],{}
        features = np.stack([p.features(frame) for p in people])
        scores = self.models.scores(features)
        pairs = paper_links(frame,people)
        events = {}
        for p, votes in zip(people,scores):
            candidate = {}
            head = p.xy[0]
            eyes = abs(p.score[1]-p.score[2])
            ears = abs(p.score[3]-p.score[4])
            turn = abs(head[0]) > .21 or eyes > .34 or ears > .38
            if p.tid in pairs:
                candidate["Paper exchange"] = pairs[p.tid]
            if p.scale >= 55:
                if votes[4] >= .40 and max(p.score[9:11]) > .4:
                    candidate['Phone'] = float(votes[4])
                elif votes[3] >= .31:
                    candidate['Paper handling'] = float(votes[3])
                if turn and (votes[1] >= .30 or (abs(head[0]) > .48 and votes[1] > .16 and votes[2] > .32)):
                    candidate['Head turn'] = float(votes[1])
                for joint in (9,10):
                    wrist = p.xy[joint]
                    away = np.linalg.norm(wrist-head) > .52
                    if p.score[joint] > .48 and wrist[1] < .48 and away and votes[2] >= .30:
                        candidate['Hand signal'] = float(votes[2])
            events[p.tid] = candidate
            if show_raw:
                for k in range(11):
                    if p.score[k] > .4:
                        cv2.circle(frame,tuple(p.joints[k,:2].astype(int)),3,(0,190,255),-1)
                center,width = self.map.seats[p.tid]
                cv2.circle(frame,tuple(center.astype(int)),int(width*.72),(210,145,15),1)
        return [p.box for p in people], [p.tid for p in people], events
