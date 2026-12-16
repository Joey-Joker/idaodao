from pathlib import Path
import math,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_fishing_regions import RegionCatalog,contains_row,plane_eligible

class Geometry(unittest.TestCase):
    def test_original_plane_gate_separate_from_xy(self):
        for group,current,expected in [(0,0,True),(1,0,False),(0,3,False),(3,3,True),(4,3,False),(0,-1,True),(3,-1,False)]:
            self.assertEqual(plane_eligible(group,current),expected)
        self.assertTrue(plane_eligible(4,3,bypass=True))
        self.assertTrue(plane_eligible(0,3,bypass=True))
    def test_native_circle_strict_radius(self):
        row=dict(shape='AREA_SHAPE_CIRCLE',x=0,y=0,radius=800)
        self.assertTrue(contains_row(row,(799,0)))
        self.assertFalse(contains_row(row,(800,0)))
        self.assertFalse(contains_row(row,(480,640)))
        self.assertTrue(contains_row(row,(0,0,999999))) # original XY function ignores Z
    def test_native_rectangle_axes_and_inclusive_edges(self):
        row=dict(shape='AREA_SHAPE_RECTANGLE',x=100,y=200,half_x=300,half_y=100)
        self.assertTrue(contains_row(row,(400,300)))
        self.assertFalse(contains_row(row,(401,200)))
        self.assertFalse(contains_row(row,(100,301)))
        self.assertTrue(contains_row(row,(-200,100)))
    def test_invalid_coordinates(self):
        row=dict(shape='AREA_SHAPE_CIRCLE',x=0,y=0,radius=800)
        for pos in [(math.nan,0),(math.inf,0),(True,0),(0,),('0',0),(1e100,0)]:
            with self.assertRaises(ValueError):contains_row(row,pos)
    def test_original_source_union(self):
        cat=RegionCatalog();rows=cat.regions(10011,80299)
        self.assertGreater(len(rows),1)
        for row in rows:self.assertTrue(cat.contains(10011,80299,(row['x'],row['y'])))
        self.assertFalse(cat.contains(10011,80299,(-1e7,-1e7)))
        rows[0]['x']=-123
        self.assertNotEqual(cat.regions(10011,80299)[0]['x'],-123)
    def test_jiangnan_all_original_fish_ids_join(self):
        cat=RegionCatalog();rows=cat.fishing_refreshes(10011)
        self.assertTrue(rows)
        self.assertTrue(all(r['geometry_complete']for r in rows))
        self.assertEqual(len({i for r in rows for i in r['region_ids']}),152)

if __name__=='__main__':unittest.main()
