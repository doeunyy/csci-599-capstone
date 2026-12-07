from typing import Dict, Any, List
from phonerepair.models import RepairJob, JobItem


def register_repair_job(job_data: Dict[str, Any]) -> Dict[str, Any]:
    job = RepairJob.parse_obj(job_data)
    return job.dict(by_alias=False)


def add_replacement_parts(job_data: Dict[str, Any], new_parts: List[Dict[str, Any]]) -> Dict[str, Any]:
    job = RepairJob.parse_obj(job_data)
    for part in new_parts:
        job.items.append(JobItem.parse_obj(part))
    job.metadata["total_estimate"] = job.calculate_total_cost()
    return job.dict(by_alias=False)


def update_job_status(job_data: Dict[str, Any], new_status: str, extra_notes: str = None) -> Dict[str, Any]:
    job = RepairJob.parse_obj(job_data)
    job.status = new_status
    if extra_notes and job.items:
        job.items[0].notes = extra_notes
    return job.dict()


def summarize_job(job_data: Dict[str, Any]) -> Dict[str, Any]:
    job = RepairJob.parse_obj(job_data)
    job_dict = job.dict()
    return {
        "job_id": job.job_id,
        "customer_name": job.customer.full_name,
        "total_cost": job.calculate_total_cost(),
        "part_count": len(job.items),
        "status": job.status,
        "emails": job.customer.alternate_emails,
        "diag_code": job.diagnostic_code,
        "diag_type": type(job.diagnostic_code).__name__,
        "checklist_done": job.checklist_done,
        "checklist_type": type(job.checklist_done).__name__,
        "priority_level": job.priority_level,
        "priority_type": type(job.priority_level).__name__,
        "dict_emails_type": type(job_dict["customer"]["alternate_emails"]).__name__,
        "dict_keys": sorted(list(job_dict.keys())),
    }
