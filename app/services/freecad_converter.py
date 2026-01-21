import subprocess
import os
import tempfile
import logging
from typing import Optional
import time

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FreeCADConverter:
    def __init__(self, freecad_path: str):
        self.freecad_path = freecad_path
        if not os.path.exists(freecad_path):
            raise FileNotFoundError(f"FreeCAD not found at: {freecad_path}")
        self.freecad_cmd_path = self._find_freecad_cmd(freecad_path)
        logger.info("FreeCAD converter initialized")
        
    def _find_freecad_cmd(self, freecad_path: str) -> Optional[str]:
        try:
            base = os.path.basename(freecad_path).lower()
            if base == "freecad.exe":
                cmd_path = os.path.join(os.path.dirname(freecad_path), "FreeCADCmd.exe")
                if os.path.exists(cmd_path):
                    return cmd_path
            return None
        except Exception:
            return None
        
    def convert_step_to_pdf(self, step_file_path: str, output_pdf_path: str, timeout: int = 300) -> bool:
        """
        Convert STEP file to PDF with engineering drawings
        
        Args:
            step_file_path: Path to input STEP file
            output_pdf_path: Path to output PDF file
            timeout: Timeout in seconds (default 300 = 5 minutes for large files)
        """
        step_file_path = os.path.normpath(step_file_path)
        output_pdf_path = os.path.normpath(output_pdf_path)
        freecad_log_path = os.path.normpath(output_pdf_path + ".freecad.log")
        
        logger.info(f"Converting: {step_file_path} -> {output_pdf_path}")
        logger.info(f"File size: {os.path.getsize(step_file_path):,} bytes")
        
        # Create temporary script
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            script_path = f.name
        
        # Skip FreeCADCmd - go directly to FreeCAD.exe since GUI is required for PDF export
        exe_candidates = [self.freecad_path]

        for idx, exe in enumerate(exe_candidates):
            logger.info(f"Attempt {idx + 1}/{len(exe_candidates)}: {os.path.basename(exe)}")
            
            try:
                # For FreeCAD.exe, minimize window
                startupinfo = None
                creationflags = 0
                if os.name == "nt":
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    startupinfo.wShowWindow = 7  # SW_SHOWMINNOACTIVE

                # Generate script
                script = self._generate_script(step_file_path, output_pdf_path, freecad_log_path)
                with open(script_path, 'w', encoding='utf-8') as wf:
                    wf.write(script)

                # Run FreeCAD
                start_time = time.time()
                cmd = [exe, script_path]
                
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    creationflags=creationflags,
                    startupinfo=startupinfo,
                )
                elapsed = time.time() - start_time
                
                logger.info(f"Completed in {elapsed:.1f}s (return code: {result.returncode})")

                # Check if PDF was created successfully FIRST
                if os.path.exists(output_pdf_path):
                    file_size = os.path.getsize(output_pdf_path)
                    if file_size > 0:
                        logger.info(f"SUCCESS: PDF created ({file_size:,} bytes)")
                        # Always show the log for troubleshooting
                        if os.path.exists(freecad_log_path):
                            with open(freecad_log_path, 'r', encoding='utf-8', errors='replace') as lf:
                                log_content = lf.read()
                            logger.info(f"FreeCAD conversion log:\n{log_content}")
                        return True
                    else:
                        logger.warning("PDF file exists but is empty")
                else:
                    logger.warning(f"PDF file not found at: {output_pdf_path}")

                # Read log to understand what happened
                if os.path.exists(freecad_log_path):
                    with open(freecad_log_path, 'r', encoding='utf-8', errors='replace') as lf:
                        log_content = lf.read()
                    logger.info(f"FreeCAD log:\n{log_content}")
                
                # Log errors
                if result.stderr:
                    logger.warning(f"STDERR: {result.stderr[:500]}")
                
                if result.returncode != 0:
                    logger.error("PDF creation failed")
                
                return False

            except subprocess.TimeoutExpired:
                logger.error(f"Timeout after {timeout}s")
                return False
            except Exception as e:
                logger.error(f"Error: {e}")
                return False
            finally:
                # Cleanup temp script after each attempt
                if os.path.exists(script_path):
                    try:
                        os.unlink(script_path)
                    except:
                        pass

        return False
    
    def _generate_script(self, step_file: str, pdf_file: str, log_file: str) -> str:
        """Generate FreeCAD Python script with proper imports"""
        step_file = step_file.replace('\\', '/')
        pdf_file = pdf_file.replace('\\', '/')
        log_file = log_file.replace('\\', '/')
        
        return f'''# -*- coding: utf-8 -*-
import FreeCAD
import FreeCADGui as Gui
import Import
import Part
import TechDraw
import os
import sys
import time

def log(msg):
    try:
        with open("{log_file}", "a", encoding="utf-8") as f:
            f.write(str(msg) + "\\n")
            f.flush()
    except:
        pass

try:
    log("="*70)
    log("STEP TO PDF CONVERSION - v3.1")
    log("="*70)
    start_time = time.time()
    
    # Import STEP file
    log(f"Importing STEP file: {step_file}")
    doc = FreeCAD.newDocument("StepDoc")
    Import.insert("{step_file}", "StepDoc")
    FreeCAD.setActiveDocument("StepDoc")
    FreeCAD.ActiveDocument = FreeCAD.getDocument("StepDoc")
    Gui.ActiveDocument = Gui.getDocument("StepDoc")
    
    log(f"Total objects imported: {{len(doc.Objects)}}")
    
    if len(doc.Objects) == 0:
        log("ERROR: No objects imported from STEP file")
        sys.exit(1)
    
    # Find the main shape object
    obj = None
    for o in reversed(doc.Objects):
        if hasattr(o, 'Shape') and o.Shape and not o.Shape.isNull():
            obj = o
            log(f"Selected object: {{obj.Label}} ({{obj.TypeId}})")
            break
    
    if not obj:
        log("ERROR: No valid Shape object found")
        sys.exit(1)
    
    # Show the object in GUI for proper rendering
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj)
    Gui.SendMsgToActiveView("ViewFit")
    
    # Analyze the shape
    shape = obj.Shape
    bbox = shape.BoundBox
    
    log(f"\\nShape Analysis:")
    log(f"  Dimensions: X={{bbox.XLength:.2f}}, Y={{bbox.YLength:.2f}}, Z={{bbox.ZLength:.2f}}")
    log(f"  Faces: {{len(shape.Faces)}}, Edges: {{len(shape.Edges)}}, Vertices: {{len(shape.Vertexes)}}")
    log(f"  Is Valid: {{shape.isValid()}}")
    log(f"  Shape Type: {{shape.ShapeType}}")
    
    max_dim = max(bbox.XLength, bbox.YLength, bbox.ZLength)
    
    # Calculate scale
    if max_dim > 0:
        target_size = 80
        scale = target_size / max_dim
        scale = max(0.5, min(10.0, scale))
    else:
        scale = 1.0
    
    log(f"Scale: {{scale:.4f}} ({{max_dim * scale:.2f}}mm on page)")
    
    # Create TechDraw page
    log("\\nCreating TechDraw page...")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    
    resource_dir = FreeCAD.getResourceDir()
    template_file = os.path.join(resource_dir, "Mod/TechDraw/Templates/ANSIB.svg")
    
    if not os.path.exists(template_file):
        log(f"ERROR: Template not found at {{template_file}}")
        sys.exit(1)
    
    template.Template = template_file
    page.Template = template
    doc.recompute()
    
    # View positions for 2x2 grid
    positions = {{
        'Front': (116, 75, FreeCAD.Vector(0, -1, 0)),
        'Top': (116, 205, FreeCAD.Vector(0, 0, -1)),
        'Right': (316, 75, FreeCAD.Vector(1, 0, 0)),
        'Iso': (316, 205, FreeCAD.Vector(1, 1, 1))
    }}
    
    log("\\nCreating views...")
    log("="*70)
    
    views_created = {{}}
    
    for view_name, (x, y, direction) in positions.items():
        try:
            log(f"\\nCreating {{view_name}} view...")
            
            view = doc.addObject("TechDraw::DrawViewPart", f"{{view_name}}View")
            page.addView(view)
            view.Source = [obj]
            view.Direction = direction
            
            if view_name == 'Iso':
                view.Scale = scale * 0.75
            else:
                view.Scale = scale
                
            view.X = x
            view.Y = y
            
            # Critical rendering properties
            view.CoarseView = False
            view.SmoothVisible = True
            view.SeamVisible = True
            view.IsoVisible = False
            view.HardHidden = False
            view.Perspective = False
            
            if hasattr(view, 'Quality'):
                view.Quality = 1.0
            if hasattr(view, 'Tolerance'):
                view.Tolerance = 0.05
                
            views_created[view_name] = view
            log(f"  Created {{view_name}} at ({{x}}, {{y}})")
            
        except Exception as e:
            log(f"  ERROR creating {{view_name}}: {{e}}")
            import traceback
            log(traceback.format_exc())
    
    if len(views_created) == 0:
        log("\\nERROR: No views created")
        sys.exit(1)
    
    log(f"\\nCreated {{len(views_created)}} views successfully")
    
    # Add labels
    label_map = {{
        'Front': 'FRONT VIEW',
        'Top': 'TOP VIEW',
        'Right': 'RIGHT SIDE VIEW',
        'Iso': 'ISOMETRIC VIEW'
    }}
    
    log("\\nAdding labels...")
    for view_name, view in views_created.items():
        try:
            lbl = doc.addObject("TechDraw::DrawViewAnnotation", f"Label{{view_name}}")
            lbl.Text = [label_map.get(view_name, view_name)]
            lbl.X = view.X
            lbl.Y = view.Y - 50
            lbl.TextSize = 3.5
            page.addView(lbl)
        except Exception as e:
            log(f"  Error adding label for {{view_name}}: {{e}}")
    
    # Recomputation
    log("\\n" + "="*70)
    log("FORCING EDGE CALCULATION")
    log("="*70)
    
    log("\\nStage 1: Initial recompute...")
    for i in range(5):
        doc.recompute()
        time.sleep(0.5)
        log(f"  Pass {{i+1}}/5")
    
    log("\\nStage 2: Individual view recomputation...")
    for view_name, view in views_created.items():
        log(f"  Recomputing {{view_name}}...")
        for i in range(3):
            try:
                view.touch()
                view.recompute()
                doc.recompute()
                time.sleep(0.5)
            except Exception as e:
                log(f"    Error: {{e}}")
    
    log("\\nStage 3: GUI refresh...")
    try:
        Gui.updateGui()
        time.sleep(1)
        Gui.SendMsgToActiveView("ViewFit")
        time.sleep(1)
    except Exception as e:
        log(f"  Error: {{e}}")
    
    log("\\nStage 4: Final recomputation...")
    for i in range(10):
        doc.recompute()
        time.sleep(1.0)
        log(f"  Pass {{i+1}}/10")
    
    try:
        Gui.updateGui()
        time.sleep(2)
    except Exception as e:
        log(f"  GUI update error: {{e}}")
    
    log("\\nEdge calculation complete")
    
    # Export to PDF
    log("\\n" + "="*70)
    log("EXPORTING TO PDF")
    log("="*70)
    
    out_dir = os.path.dirname("{pdf_file}")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    
    exported = False
    
    try:
        import TechDrawGui
        log("TechDrawGui imported")
        
        log("Waiting for final rendering...")
        time.sleep(3)
        
        # Method 1: Standard export
        try:
            log("Attempting TechDrawGui.exportPageAsPdf()...")
            TechDrawGui.exportPageAsPdf(page, "{pdf_file}")
            time.sleep(2)
            
            if os.path.exists("{pdf_file}") and os.path.getsize("{pdf_file}") > 0:
                size = os.path.getsize("{pdf_file}")
                log(f"✓ PDF exported successfully: {{size:,}} bytes")
                exported = True
            else:
                log("✗ PDF not created or empty")
        except Exception as e:
            log(f"✗ Standard export failed: {{e}}")
        
        # Method 2: ViewObject save
        if not exported:
            try:
                log("Attempting page.ViewObject.save()...")
                if hasattr(page, "ViewObject") and page.ViewObject:
                    page.ViewObject.save("{pdf_file}")
                    time.sleep(2)
                    
                    if os.path.exists("{pdf_file}") and os.path.getsize("{pdf_file}") > 0:
                        size = os.path.getsize("{pdf_file}")
                        log(f"✓ PDF exported via ViewObject: {{size:,}} bytes")
                        exported = True
            except Exception as e:
                log(f"✗ ViewObject export failed: {{e}}")
        
        # Method 3: GUI selection export
        if not exported:
            try:
                log("Attempting GUI selection export...")
                Gui.Selection.clearSelection()
                Gui.activeDocument().setEdit(page.Name)
                time.sleep(1)
                TechDrawGui.exportPageAsPdf(page, "{pdf_file}")
                time.sleep(2)
                
                if os.path.exists("{pdf_file}") and os.path.getsize("{pdf_file}") > 0:
                    size = os.path.getsize("{pdf_file}")
                    log(f"✓ PDF exported via GUI: {{size:,}} bytes")
                    exported = True
            except Exception as e:
                log(f"✗ GUI export failed: {{e}}")
        
        if not exported:
            log("\\nERROR: All export methods failed")
            sys.exit(1)
            
    except Exception as e:
        log(f"\\nFATAL ERROR during export: {{e}}")
        import traceback
        log(traceback.format_exc())
        sys.exit(1)
    
    # Verification
    if os.path.exists("{pdf_file}") and os.path.getsize("{pdf_file}") > 0:
        elapsed = time.time() - start_time
        size = os.path.getsize("{pdf_file}")
        
        log("\\n" + "="*70)
        log("CONVERSION COMPLETE")
        log("="*70)
        log(f"  File: {pdf_file}")
        log(f"  Size: {{size:,}} bytes")
        log(f"  Time: {{elapsed:.1f}}s")
        log(f"  Views: {{len(views_created)}}")
        log("="*70)
        
        if size < 20000:
            log("\\n⚠ WARNING: Small PDF size detected")
            log("The PDF may have rendering issues.")
    else:
        log("\\nERROR: PDF not created")
        sys.exit(1)
    
    # Cleanup
    log("\\nCleaning up...")
    FreeCAD.closeDocument("StepDoc")
    sys.exit(0)

except Exception as e:
    log("\\n" + "="*70)
    log(f"FATAL ERROR: {{str(e)}}")
    log("="*70)
    import traceback
    log(traceback.format_exc())
    sys.exit(1)
'''