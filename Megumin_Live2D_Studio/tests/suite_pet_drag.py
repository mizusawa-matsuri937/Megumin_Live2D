"""Native motion must drive only pet physics, never translate the canvas twice."""
from pathlib import Path
import unittest

from suite_task11_pet_ux import _extract_js_function, _run_jsc


class PetDrag(unittest.TestCase):
    def test_drag_input_coalesces_and_never_moves_the_model(self):
        html = (Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
        handler = _extract_js_function(html, "handleMeguminNativeEvent")
        physics = _extract_js_function(html, "queuePetDragPhysics")
        result = _run_jsc(physics + "\n" + handler + """
            let petTravelX=0, petTravelY=0, petTravelFrame=null;
            let isPetMode=true, document={hidden:false}, queue=[];
            const requestAnimationFrame=cb=>queue.push(cb);
            let solver={dragNormX:0,dragNormY:0};
            let stage={model:{x:100,y:330,width:400},physicsEnabled:true,physicsEngine:solver};
            const move=(dx,dy)=>handleMeguminNativeEvent({detail:{type:'characterMoved',dx,dy}});
            move(10,-5); move(8,-4);
            let count=queue.length;
            queue.shift()();
            const first={...solver};
            move(-1000,1000); queue.shift()();
            move(NaN,Infinity);
            document.hidden=true; move(100,2);
            document.hidden=false; isPetMode=false; move(12,4);
            isPetMode=true; stage.physicsEnabled=false; move(1,1);
            print(JSON.stringify({count,first,solver,model:stage.model,remaining:queue.length}));
        """)
        self.assertEqual(result["count"], 1)
        self.assertAlmostEqual(result["first"]["dragNormX"], .1)
        self.assertAlmostEqual(result["first"]["dragNormY"], -.05)
        self.assertAlmostEqual(result["solver"]["dragNormX"], -.25)
        self.assertAlmostEqual(result["solver"]["dragNormY"], .30)
        self.assertEqual(result["model"], {"x": 100, "y": 330, "width": 400})
        self.assertEqual(result["remaining"], 0)
