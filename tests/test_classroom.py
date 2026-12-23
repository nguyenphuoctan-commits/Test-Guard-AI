import unittest
import numpy as np
from classroom import SeatMap, Observation, ReviewModels, Classroom, paper_links


def person(x, wrist=None):
    k = np.zeros((17,3),float)
    k[:,:] = (x,75,.94)
    k[5],k[6] = (x+30,75,.9),(x-30,75,.9)
    if wrist is not None:
        k[9] = (wrist,130,.9)
    return Observation(np.r_[x-50,10,x+50,175,.85,k.ravel()])


class ClassroomTest(unittest.TestCase):
    def test_seats_do_not_follow_detection_order(self):
        seats = SeatMap()
        seats.update([person(70),person(250)])
        seats.update([])
        self.assertEqual([p.tid for p in seats.update([person(245),person(78)])],[2,1])

    def test_exchange_needs_light_sheet_and_pair(self):
        people = SeatMap().update([person(70,150),person(250,175)])
        image = np.zeros((250,350,3),np.uint8)
        self.assertFalse(paper_links(image,people))
        image[112:145,146:186] = 225
        self.assertEqual(set(paper_links(image,people)),{1,2})
        self.assertFalse(paper_links(image,people[:1]))

    def test_weights_and_empty_frame(self):
        model = ReviewModels()
        im = np.zeros((250,350,3),np.uint8)
        self.assertEqual(Classroom(model).analyze(im,[]),([],[],{}))
        probs = model.scores(np.array([person(120).features(im)]))
        self.assertEqual(probs.shape,(1,5))
        self.assertAlmostEqual(float(probs.sum()),1.,places=5)
